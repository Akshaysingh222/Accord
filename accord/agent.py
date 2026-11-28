"""Accord agent: perceive -> decide -> (gate) -> act -> observe -> recover.

Advice is cheap and reversible, so Accord explains on any usable fact.
Acting (filing an application on e-Seva) is gated: every gate must pass, and every gate's result is logged.
"""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from accord.engine import Decision, Verdict, evaluate
from accord.eseva import ESeva, PortalDown, PortalRefused
from accord.extract import Fact, Status, engine_facts, reconcile
from accord.flip import FlipReport, minimal_flip
from accord.model import Outcome
from accord.schemes import SCHEMES


@dataclass
class Gate:
    name: str
    passed: bool
    detail: str


@dataclass
class Assessment:
    citizen_id: str
    scheme_id: str
    facts: dict[str, Fact]
    report: FlipReport
    gates: list[Gate]

    @property
    def decision(self) -> Decision:
        return self.report.decision

    @property
    def can_submit(self) -> bool:
        return all(g.passed for g in self.gates if g.name != "G5 person approved")


class Audit:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT,
                                         event TEXT, citizen_id TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);""")
        db.commit()

    def log(self, event: str, citizen_id: str = "", actor: str = "accord", **detail):
        self.db.execute("INSERT INTO audit(ts, actor, event, citizen_id, detail) VALUES (?,?,?,?,?)",
                        (time.time(), actor, event, citizen_id, json.dumps(detail, default=str)))
        self.db.commit()

    def rows(self, limit: int = 200) -> list[dict]:
        cur = self.db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


class Accord:
    def __init__(self, eseva: Optional[ESeva] = None, db_path: str = "accord.db"):
        self.eseva = eseva or ESeva()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.audit = Audit(self.db)

    # ---------- kill switch ----------
    @property
    def paused(self) -> bool:
        r = self.db.execute("SELECT v FROM settings WHERE k='paused'").fetchone()
        return bool(r and r[0] == "1")

    def set_paused(self, paused: bool, actor: str = "operator"):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES ('paused', ?)", ("1" if paused else "0",))
        self.db.commit()
        self.audit.log("pause" if paused else "resume", actor=actor)

    # ---------- perceive + decide ----------
    def assess(self, citizen_id: str, scheme_id: str, statement: str = "",
               confirmations: Optional[dict] = None, approved: bool = False, use_llm: bool = True) -> Assessment:
        scheme = SCHEMES[scheme_id]
        registry = self.eseva.registry_lookup(citizen_id)
        facts = reconcile(scheme, statement, registry, confirmations, use_llm=use_llm)
        report = minimal_flip(scheme, engine_facts(facts))
        gates = self._gates(citizen_id, scheme_id, facts, report, approved)
        a = Assessment(citizen_id, scheme_id, facts, report, gates)
        self.audit.log("assess", citizen_id, scheme=scheme_id, verdict=report.decision.verdict.value,
                       failed=[r.clause for r in report.decision.failed],
                       missing=list(report.decision.missing_facts),
                       flips=[[c.field for c in fl.changes] for fl in report.flips],
                       blockers=[b.rule.clause for b in report.blockers],
                       facts={n: [str(f.value), f.status.value, f.sources] for n, f in facts.items()},
                       gates={g.name: g.passed for g in gates})
        return a

    def _gates(self, citizen_id, scheme_id, facts, report, approved) -> list[Gate]:
        d = report.decision
        used = set()
        for r in d.results:
            if r.outcome in (Outcome.PASS, Outcome.FAIL):
                used.add(r.field)
        scheme = SCHEMES[scheme_id]
        for rule in scheme.rules:
            if rule.applies_if:
                used.add(rule.applies_if[0])
        used = {u for u in used if u in facts}
        unconfirmed = sorted(n for n in used if facts[n].status == Status.STATED)
        conflicts = sorted(n for n in used if facts[n].status == Status.CONFLICT)
        live = self.eseva.find_live(citizen_id, scheme_id)
        label = lambda ns: ", ".join(scheme.field(n).label for n in ns)
        return [
            Gate("G1 not paused", not self.paused, "Operator has paused all actions." if self.paused else "Running."),
            Gate("G2 eligible", d.verdict == Verdict.ELIGIBLE, f"Verdict: {d.verdict.value}."),
            Gate("G3 facts verified", not unconfirmed,
                 "All facts come from the registry or your confirmation." if not unconfirmed
                 else f"Only stated, not verified or confirmed: {label(unconfirmed)}."),
            Gate("G4 no conflicts", not conflicts,
                 "No statement/registry conflicts." if not conflicts else f"Conflicts: {label(conflicts)}."),
            Gate("G5 person approved", approved, "You approved filing." if approved else "Waiting for your approval."),
            Gate("G6 not already filed", live is None,
                 "No live application." if live is None else f"Already filed as {live.app_id} ({live.status})."),
        ]

    # ---------- act ----------
    def submit(self, a: Assessment, approved: bool) -> dict:
        gates = self._gates(a.citizen_id, a.scheme_id, a.facts, a.report, approved)
        failed = [g for g in gates if not g.passed]
        if failed:
            self.audit.log("submit_refused", a.citizen_id, scheme=a.scheme_id,
                           gates={g.name: g.detail for g in failed})
            return {"ok": False, "refused": True, "gates": failed,
                    "message": "Not filed. " + " ".join(g.detail for g in failed)}

        payload = {n: f.value for n, f in a.facts.items() if f.value is not None}
        for attempt in (1, 2):
            try:
                app = self.eseva.submit(a.citizen_id, a.scheme_id, payload)
                self.audit.log("submitted", a.citizen_id, scheme=a.scheme_id, app_id=app.app_id, attempt=attempt)
                return {"ok": True, "app": app, "message": f"Filed as {app.app_id}. You can withdraw it until it is processed (ES-1)."}
            except PortalDown as e:
                # OBSERVE before retrying: the write may have happened even though we saw a timeout.
                live = self.eseva.find_live(a.citizen_id, a.scheme_id)
                self.audit.log("portal_down", a.citizen_id, scheme=a.scheme_id, error=str(e), attempt=attempt,
                               found_existing=live.app_id if live else None)
                if live:
                    return {"ok": True, "app": live,
                            "message": f"e-Seva timed out, but the application did go through: {live.app_id}. Not re-filed."}
        self.audit.log("escalated", a.citizen_id, scheme=a.scheme_id, reason="portal down twice")
        return {"ok": False, "refused": False,
                "message": "e-Seva is not responding. Nothing was filed (checked twice). Try again later, or visit an e-Seva centre."}

    # ---------- recover ----------
    def withdraw(self, app_id: str, actor: str = "person") -> dict:
        try:
            app = self.eseva.withdraw(app_id)
            self.audit.log("withdrawn", app.citizen_id, actor=actor, app_id=app_id)
            return {"ok": True, "app": app, "message": f"{app_id} withdrawn. You can apply again any time (ES-1)."}
        except PortalRefused as e:
            self.audit.log("withdraw_refused", actor=actor, app_id=app_id, reason=str(e))
            return {"ok": False, "message": str(e)}
        except PortalDown as e:
            st = self.eseva.status(app_id)
            self.audit.log("portal_down", actor=actor, app_id=app_id, error=str(e), status_after=st.status)
            if st.status == "withdrawn":
                return {"ok": True, "app": st, "message": f"{app_id} withdrawn (confirmed after a timeout)."}
            return {"ok": False, "message": "e-Seva timed out. The application is still active. Try withdrawing again."}
