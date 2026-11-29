"""Accord agent: perceive -> decide -> (gate) -> act -> observe -> recover.

Advice is cheap and reversible, so Accord explains on any usable fact.
Acting (filing an application on e-Seva) is gated: every gate must pass, and every gate's result is logged.
Every action records WHO did it: an OTP-verified citizen, or a named e-Seva operator.
"""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Optional

from accord.engine import Decision, Verdict
from accord.eseva import ESeva, PortalDown, PortalRefused
from accord.extract import Fact, ReadReport, Status, engine_facts, reconcile
from accord.flip import FlipReport, minimal_flip
from accord.model import Outcome
from accord.schemes import SCHEMES


@dataclass(frozen=True)
class Actor:
    kind: str                         # "citizen" | "operator" | "anonymous"
    id: str = ""                      # citizen id or operator name
    verified_for: Optional[str] = None  # citizen id whose OTP this session passed

    @property
    def label(self) -> str:
        if self.kind == "citizen":
            return f"citizen:{self.id}" + (" (OTP-verified)" if self.verified_for == self.id else " (unverified)")
        if self.kind == "operator":
            return f"operator:{self.id}"
        return "anonymous"


ANON = Actor("anonymous")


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
    read: ReadReport

    @property
    def decision(self) -> Decision:
        return self.report.decision

    @property
    def can_submit(self) -> bool:
        """Everything except the person's final approval tick."""
        return all(g.passed for g in self.gates if not g.name.startswith("G5"))

    @property
    def conflicts(self) -> list[str]:
        return [n for n, f in self.facts.items() if f.status in (Status.CONFLICT, Status.SELF_CONFLICT)]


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

    def clear(self):
        self.db.execute("DELETE FROM audit")
        self.db.commit()


class Accord:
    def __init__(self, eseva: Optional[ESeva] = None, db_path: str = "accord.db"):
        self.eseva = eseva or ESeva()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.audit = Audit(self.db)

    # ---------- kill switch (operators only) ----------
    @property
    def paused(self) -> bool:
        r = self.db.execute("SELECT v FROM settings WHERE k='paused'").fetchone()
        return bool(r and r[0] == "1")

    def set_paused(self, paused: bool, actor: Actor) -> bool:
        if actor.kind != "operator":
            self.audit.log("pause_refused", actor=actor.label, reason="only operators can pause")
            return False
        self.db.execute("INSERT OR REPLACE INTO settings VALUES ('paused', ?)", ("1" if paused else "0",))
        self.db.commit()
        self.audit.log("pause" if paused else "resume", actor=actor.label)
        return True

    # ---------- perceive + decide ----------
    def assess(self, citizen_id: str, scheme_id: str, statement: str = "",
               confirmations: Optional[dict] = None, approved: bool = False, use_llm: bool = True,
               corrections: Optional[set] = None, actor: Actor = ANON, log: bool = True) -> Assessment:
        scheme = SCHEMES[scheme_id]
        registry = self.eseva.registry_lookup(citizen_id)
        facts, read = reconcile(scheme, statement, registry, confirmations, use_llm=use_llm, corrections=corrections)
        report = minimal_flip(scheme, engine_facts(facts))
        gates = self._gates(citizen_id, scheme_id, facts, report, approved, actor)
        a = Assessment(citizen_id, scheme_id, facts, report, gates, read)
        if log:
            self.audit.log("assess", citizen_id, actor=actor.label, scheme=scheme_id,
                           verdict=report.decision.verdict.value,
                           failed=[r.clause for r in report.decision.failed],
                           missing=list(report.decision.missing_facts),
                           flips=[[c.field for c in fl.changes] for fl in report.flips],
                           blockers=[b.rule.clause for b in report.blockers],
                           unread=read.reading.unread, ambiguous=list(read.reading.ambiguous),
                           facts={n: [str(f.value), f.status.value, f.sources] for n, f in facts.items()},
                           gates={g.name: g.passed for g in gates})
        return a

    def _gates(self, citizen_id, scheme_id, facts, report, approved, actor: Actor) -> list[Gate]:
        d = report.decision
        scheme = SCHEMES[scheme_id]
        used = {r.field for r in d.results if r.outcome in (Outcome.PASS, Outcome.FAIL, Outcome.UNKNOWN)}
        used |= {rule.applies_if[0] for rule in scheme.rules if rule.applies_if}
        used = {u for u in used if u in facts}
        unconfirmed = sorted(n for n in used if facts[n].status == Status.STATED)
        conflicts = sorted(n for n in facts if facts[n].status in (Status.CONFLICT, Status.SELF_CONFLICT))
        live = self.eseva.find_live(citizen_id, scheme_id)
        label = lambda ns: ", ".join(scheme.field(n).label for n in ns)
        verified = actor.kind == "citizen" and actor.verified_for == citizen_id
        return [
            Gate("G0 identity verified", verified,
                 "Applicant verified by one-time code to their registered mobile." if verified
                 else "Applicant has not verified their identity with a one-time code."),
            Gate("G1 not paused", not self.paused, "An operator has paused all actions." if self.paused else "Running."),
            Gate("G2 eligible", d.verdict == Verdict.ELIGIBLE, f"Verdict: {d.verdict.value.replace('_', ' ')}."),
            Gate("G3 facts verified", not unconfirmed,
                 "Every fact comes from the registry or the applicant's confirmation." if not unconfirmed
                 else f"Stated but not verified or confirmed: {label(unconfirmed)}."),
            Gate("G4 no conflicts", not conflicts,
                 "No conflicts with the registry or within the applicant's own answers." if not conflicts
                 else f"Conflicting: {label(conflicts)}."),
            Gate("G5 applicant approval", approved,
                 "The applicant approved filing." if approved else "Waiting for the applicant to tick approval below."),
            Gate("G6 not already filed", live is None,
                 "No live application for this scheme." if live is None else f"Already filed as {live.app_id} ({live.status})."),
        ]

    # ---------- act ----------
    def submit(self, a: Assessment, approved: bool, actor: Actor = ANON) -> dict:
        gates = self._gates(a.citizen_id, a.scheme_id, a.facts, a.report, approved, actor)
        failed = [g for g in gates if not g.passed]
        if failed:
            self.audit.log("submit_refused", a.citizen_id, actor=actor.label, scheme=a.scheme_id,
                           gates={g.name: g.detail for g in failed})
            return {"ok": False, "refused": True, "gates": failed,
                    "message": "Not filed. " + " ".join(g.detail for g in failed)}

        payload = {n: f.value for n, f in a.facts.items() if f.value is not None}
        for attempt in (1, 2):
            try:
                app = self.eseva.submit(a.citizen_id, a.scheme_id, payload)
                self.audit.log("submitted", a.citizen_id, actor=actor.label, scheme=a.scheme_id,
                               app_id=app.app_id, attempt=attempt)
                return {"ok": True, "app": app,
                        "message": f"Filed as {app.app_id}. You can withdraw it until it is processed (ES-1)."}
            except PortalDown as e:
                # OBSERVE before retrying: the write may have happened even though we saw a timeout.
                live = self.eseva.find_live(a.citizen_id, a.scheme_id)
                self.audit.log("portal_down", a.citizen_id, actor=actor.label, scheme=a.scheme_id, error=str(e),
                               attempt=attempt, found_existing=live.app_id if live else None)
                if live:
                    return {"ok": True, "app": live,
                            "message": f"e-Seva timed out, but the application did go through: {live.app_id}. Not re-filed."}
        esc = self.eseva.escalate(a.citizen_id, a.scheme_id, "portal_unreachable",
                                  "Filing failed twice; nothing was filed (checked after each attempt).")
        self.audit.log("escalated", a.citizen_id, actor=actor.label, scheme=a.scheme_id, escalation=esc,
                       reason="portal down twice")
        return {"ok": False, "refused": False,
                "message": f"e-Seva is not responding. Nothing was filed (checked twice). Ticket #{esc} has been "
                           "placed in the e-Seva operator queue so a person follows up."}

    def request_help(self, citizen_id: str, scheme_id: str, reason: str, detail: str, actor: Actor) -> int:
        esc = self.eseva.escalate(citizen_id, scheme_id, reason, detail)
        self.audit.log("escalated", citizen_id, actor=actor.label, scheme=scheme_id, escalation=esc, reason=reason)
        return esc

    def resolve(self, esc_id: int, resolution: str, actor: Actor) -> bool:
        if actor.kind != "operator":
            return False
        self.eseva.resolve_escalation(esc_id, resolution, actor.id)
        self.audit.log("escalation_resolved", actor=actor.label, escalation=esc_id, resolution=resolution)
        return True

    # ---------- recover ----------
    def withdraw(self, app_id: str, actor: Actor = ANON) -> dict:
        try:
            app = self.eseva.status(app_id)
        except PortalRefused as e:
            return {"ok": False, "message": str(e)}
        allowed = actor.kind == "operator" or (actor.kind == "citizen" and actor.verified_for == app.citizen_id)
        if not allowed:
            self.audit.log("withdraw_refused", app.citizen_id, actor=actor.label, app_id=app_id,
                           reason="not the verified applicant or an operator")
            return {"ok": False, "message": "Only the verified applicant or an e-Seva operator can withdraw this."}
        try:
            app = self.eseva.withdraw(app_id)
            self.audit.log("withdrawn", app.citizen_id, actor=actor.label, app_id=app_id)
            return {"ok": True, "app": app, "message": f"{app_id} withdrawn. You can apply again any time (ES-1)."}
        except PortalRefused as e:
            self.audit.log("withdraw_refused", app.citizen_id, actor=actor.label, app_id=app_id, reason=str(e))
            return {"ok": False, "message": str(e)}
        except PortalDown as e:
            st = self.eseva.status(app_id)
            self.audit.log("portal_down", app.citizen_id, actor=actor.label, app_id=app_id, error=str(e),
                           status_after=st.status)
            if st.status == "withdrawn":
                return {"ok": True, "app": st, "message": f"{app_id} withdrawn (confirmed after a timeout)."}
            return {"ok": False, "message": "e-Seva timed out. The application is still active. Try withdrawing again."}
