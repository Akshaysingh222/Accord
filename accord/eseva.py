"""Navgarh e-Seva: a mock government portal with real side effects (SQLite).

Operations (see RULEBOOK.md Part C):
  registry_lookup   read verified records from the Document Registry
  submit            file an application (idempotent: the same request twice -> one application)
  withdraw          ES-1: allowed until the application is processed
  process_pending   ES-2: the government's own officer decides; after this, no withdrawal
  status / list
Failure injection: set ESEVA_FAIL_RATE=0.3 to make submit/withdraw randomly fail with PortalDown,
so you can demo how the agent handles an unreliable government system.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sqlite3
import copy
import time
from dataclasses import dataclass
from typing import Any, Optional


def valid_mobile(m: str) -> bool:
    """Indian mobile numbers: 10 digits starting 6-9."""
    return bool(re.fullmatch(r"[6-9]\d{9}", (m or "").strip()))


class PortalDown(Exception):
    """e-Seva did not respond. The request may or may not have gone through."""


class PortalRefused(Exception):
    """e-Seva refused the operation (e.g. withdrawing an already-processed application)."""


# ---------- seed data: the Document Registry (fictional citizens) ----------

REGISTRY: dict[str, dict[str, Any]] = {
    "NV-1001": {"mobile": "9876504321", "name": "Asha Verma", "facts": {
        "applicant_type": "fresh", "course_mode": "regular", "institution_recognised": True,
        "domicile_years": 6, "class12_pct": 88.4, "family_income": 308000, "income_certificate": "expired",
        "is_resident": True, "age": 19}},
    "NV-1002": {"mobile": "9812207788", "name": "Ravi Kumar", "facts": {
        "is_resident": True, "age": 34, "workdays_12m": 78, "monthly_income": 14500,
        "has_bank_account": False, "govt_employee": False}},
    "NV-1003": {"mobile": "9900112233", "name": "Meena Das", "facts": {
        "applicant_type": "fresh", "course_mode": "regular", "institution_recognised": True,
        "other_scholarship": False, "domicile_years": 12, "class12_pct": 91.0, "family_income": 240000,
        "income_certificate": "valid", "is_resident": True, "age": 18}},
    "NV-1004": {"mobile": "9822334455", "name": "Imran Shaikh", "facts": {
        "is_resident": True, "age": 63, "workdays_12m": 150, "monthly_income": 12000,
        "has_bank_account": True, "govt_employee": False}},
    "NV-1005": {"mobile": "9933445566", "name": "Kavya Rao", "facts": {
        "applicant_type": "renewal", "course_mode": "regular", "institution_recognised": True,
        "other_scholarship": False, "domicile_years": 4, "last_exam_pct": 64.0, "attendance_pct": 71.5,
        "is_resident": True, "age": 20}},
    "NV-1006": {"mobile": "9844556677", "name": "Suresh Patil", "facts": {
        # govt_employee deliberately missing from the registry -> Accord must ask, not guess
        "is_resident": True, "age": 41, "workdays_12m": 130, "monthly_income": 26500,
        "has_bank_account": True}},
}


@dataclass(frozen=True)
class Application:
    app_id: str
    citizen_id: str
    scheme_id: str
    status: str            # submitted | withdrawn | approved | rejected
    officer_note: str
    created_at: float
    updated_at: float


class ESeva:
    def __init__(self, path: str = "eseva.db", fail_rate: Optional[float] = None, seed: Optional[int] = None):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.fail_rate = float(os.getenv("ESEVA_FAIL_RATE", "0")) if fail_rate is None else fail_rate
        self.rng = random.Random(seed)
        self.registry = copy.deepcopy(REGISTRY)      # this instance's Document Registry (corrections apply here)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS registry_corrections(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, citizen_id TEXT,
            field TEXT, old_value TEXT, new_value TEXT, note TEXT, operator TEXT, escalation_id INTEGER);
        CREATE TABLE IF NOT EXISTS otp_limits(target TEXT PRIMARY KEY, fails INTEGER, sends INTEGER,
            window_start REAL, locked_until REAL);
        CREATE TABLE IF NOT EXISTS otps(target TEXT PRIMARY KEY, code TEXT, expires REAL, tries INTEGER);
        CREATE TABLE IF NOT EXISTS escalations(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, citizen_id TEXT,
            scheme_id TEXT, reason TEXT, detail TEXT, status TEXT, resolution TEXT, resolved_by TEXT, resolved_at REAL);
        CREATE TABLE IF NOT EXISTS applications(
            app_id TEXT PRIMARY KEY, idem_key TEXT UNIQUE, citizen_id TEXT, scheme_id TEXT,
            facts TEXT, status TEXT, officer_note TEXT, created_at REAL, updated_at REAL);
        """)
        self.db.commit()
        for r in self.db.execute("SELECT citizen_id, field, new_value FROM registry_corrections ORDER BY id"):
            self._apply_correction(r["citizen_id"], r["field"], json.loads(r["new_value"]))

    # --- helpers ---
    def _maybe_fail(self, op: str):
        if self.fail_rate and self.rng.random() < self.fail_rate:
            raise PortalDown(f"e-Seva timed out during {op}")

    def _row(self, r) -> Application:
        return Application(r["app_id"], r["citizen_id"], r["scheme_id"], r["status"],
                           r["officer_note"] or "", r["created_at"], r["updated_at"])

    # --- operations ---
    def registry_lookup(self, citizen_id: str) -> Optional[dict]:
        rec = self.registry.get(citizen_id)
        return None if rec is None else {"name": rec["name"], "facts": dict(rec["facts"])}

    def _apply_correction(self, citizen_id: str, field: str, value: Any):
        rec = self.registry.setdefault(citizen_id, {"name": "New applicant", "facts": {}})
        rec["facts"][field] = value

    def correct_record(self, citizen_id: str, field: str, value: Any, note: str, operator: str,
                       escalation_id: Optional[int] = None):
        """ES-3: an e-Seva operator corrects the Document Registry, with a reason. Logged; never silent."""
        old = (self.registry.get(citizen_id) or {"facts": {}})["facts"].get(field)
        self.db.execute("INSERT INTO registry_corrections(ts,citizen_id,field,old_value,new_value,note,operator,escalation_id)"
                        " VALUES (?,?,?,?,?,?,?,?)", (time.time(), citizen_id, field, json.dumps(old), json.dumps(value),
                                                      note, operator, escalation_id))
        self.db.commit()
        self._apply_correction(citizen_id, field, value)
        return old

    def corrections(self, citizen_id: Optional[str] = None) -> list[dict]:
        q, a = "SELECT * FROM registry_corrections", ()
        if citizen_id:
            q, a = q + " WHERE citizen_id=?", (citizen_id,)
        return [dict(r) for r in self.db.execute(q + " ORDER BY id DESC", a)]

    @staticmethod
    def idempotency_key(citizen_id: str, scheme_id: str) -> str:
        # one live application per citizen per scheme
        return hashlib.sha256(f"{citizen_id}|{scheme_id}".encode()).hexdigest()[:16]

    def find_live(self, citizen_id: str, scheme_id: str) -> Optional[Application]:
        r = self.db.execute("SELECT * FROM applications WHERE citizen_id=? AND scheme_id=? AND status!='withdrawn'",
                            (citizen_id, scheme_id)).fetchone()
        return self._row(r) if r else None

    def submit(self, citizen_id: str, scheme_id: str, facts: dict) -> Application:
        live = self.find_live(citizen_id, scheme_id)
        if live:                       # idempotent: never file twice
            return live
        self._maybe_fail("submit (before write)")
        now = time.time()
        app_id = f"ES-{scheme_id.upper()}-{int(now * 1000) % 10_000_000:07d}"
        self.db.execute("INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?)",
                        (app_id, self.idempotency_key(citizen_id, scheme_id) + f"-{now}", citizen_id,
                         scheme_id, json.dumps(facts), "submitted", "", now, now))
        self.db.commit()
        self._maybe_fail("submit (after write)")   # the nasty case: written, but caller sees a timeout
        return self.status(app_id)

    def withdraw(self, app_id: str) -> Application:
        app = self.status(app_id)
        if app.status != "submitted":
            raise PortalRefused(f"Cannot withdraw: application is '{app.status}' (RULEBOOK ES-2).")
        self._maybe_fail("withdraw")
        self.db.execute("UPDATE applications SET status='withdrawn', updated_at=? WHERE app_id=?",
                        (time.time(), app_id))
        self.db.commit()
        return self.status(app_id)

    def status(self, app_id: str) -> Application:
        r = self.db.execute("SELECT * FROM applications WHERE app_id=?", (app_id,)).fetchone()
        if not r:
            raise PortalRefused(f"No application {app_id}")
        return self._row(r)

    def list(self, citizen_id: Optional[str] = None) -> list[Application]:
        q, a = "SELECT * FROM applications", ()
        if citizen_id:
            q, a = q + " WHERE citizen_id=?", (citizen_id,)
        return [self._row(r) for r in self.db.execute(q + " ORDER BY created_at DESC", a)]

    def process_pending(self) -> list[Application]:
        """The government's own officer applies the rulebook to the *registry* record (ES-3)."""
        from accord.engine import Verdict, evaluate
        from accord.schemes import SCHEMES
        out = []
        for r in self.db.execute("SELECT * FROM applications WHERE status='submitted'").fetchall():
            reg = (self.registry_lookup(r["citizen_id"]) or {"facts": {}})["facts"]
            facts = {**json.loads(r["facts"]), **reg}
            d = evaluate(SCHEMES[r["scheme_id"]], facts)
            if d.verdict == Verdict.ELIGIBLE:
                status, note = "approved", "Approved by e-Seva officer."
            else:
                why = d.failed[0].clause + ": " + d.failed[0].explanation if d.failed else \
                    "Missing records: " + ", ".join(d.missing_facts)
                status, note = "rejected", why
            self.db.execute("UPDATE applications SET status=?, officer_note=?, updated_at=? WHERE app_id=?",
                            (status, note, time.time(), r["app_id"]))
            out.append(r["app_id"])
        self.db.commit()
        return [self.status(a) for a in out]

    # --- identity: one-time passwords to the mobile number on record (simulated SMS) ---
    def mobile_for(self, citizen_id: str) -> Optional[str]:
        return self.registry.get(citizen_id, {}).get("mobile")

    # Limits are per APPLICANT, not per code, so asking for a new code never resets the count.
    MAX_FAILS = 5          # wrong codes per applicant per window, then locked
    MAX_SENDS = 3          # codes per applicant per window
    WINDOW = 15 * 60       # seconds
    LOCK = 15 * 60

    def _limits(self, applicant: str):
        now = time.time()
        r = self.db.execute("SELECT * FROM otp_limits WHERE target=?", (applicant,)).fetchone()
        if not r or now - r["window_start"] > self.WINDOW and now >= (r["locked_until"] or 0):
            self.db.execute("INSERT OR REPLACE INTO otp_limits VALUES (?,0,0,?,0)", (applicant, now))
            self.db.commit()
            r = self.db.execute("SELECT * FROM otp_limits WHERE target=?", (applicant,)).fetchone()
        return r

    def otp_locked(self, applicant: str) -> Optional[str]:
        r = self._limits(applicant)
        if (r["locked_until"] or 0) > time.time():
            mins = int((r["locked_until"] - time.time()) // 60) + 1
            return f"Too many wrong codes. Verification is locked for {mins} more minute(s)."
        return None

    def send_otp(self, applicant: str, mobile: str) -> tuple[Optional[str], str]:
        """Send a code for `applicant` to `mobile`. Returns (code or None, message). The demo shows the code
        on screen as a 'simulated SMS'; in real life it goes by SMS."""
        lock = self.otp_locked(applicant)
        if lock:
            return None, lock
        r = self._limits(applicant)
        if r["sends"] >= self.MAX_SENDS:
            return None, "Code limit reached (3 per 15 minutes). Use the last code you received, or try later."
        code = f"{self.rng.randint(0, 999999):06d}"
        self.db.execute("INSERT OR REPLACE INTO otps VALUES (?,?,?,0)", (applicant, code, time.time() + 300))
        self.db.execute("UPDATE otp_limits SET sends=sends+1 WHERE target=?", (applicant,))
        self.db.commit()
        return code, f"Code sent ({self.MAX_SENDS - r['sends'] - 1} resend(s) left)."

    def verify_otp(self, applicant: str, code: str) -> tuple[bool, str]:
        lock = self.otp_locked(applicant)
        if lock:
            return False, lock
        r = self.db.execute("SELECT code, expires FROM otps WHERE target=?", (applicant,)).fetchone()
        if not r:
            return False, "No code was sent. Request one."
        if time.time() > r["expires"]:
            return False, "The code has expired. Request a new one."
        if code.strip() != r["code"]:
            self.db.execute("UPDATE otp_limits SET fails=fails+1 WHERE target=?", (applicant,))
            lim = self._limits(applicant)
            left = self.MAX_FAILS - lim["fails"]
            if left <= 0:
                self.db.execute("UPDATE otp_limits SET locked_until=? WHERE target=?", (time.time() + self.LOCK, applicant))
                self.db.execute("DELETE FROM otps WHERE target=?", (applicant,))
                self.db.commit()
                return False, "Too many wrong codes. Verification is locked for 15 minutes."
            self.db.commit()
            return False, f"Wrong code. {left} attempt(s) left before a 15-minute lock."
        self.db.execute("DELETE FROM otps WHERE target=?", (applicant,))
        self.db.execute("UPDATE otp_limits SET fails=0 WHERE target=?", (applicant,))
        self.db.commit()
        return True, "Verified."

    # --- escalation queue: where "ask a human" actually goes ---
    def escalate(self, citizen_id: str, scheme_id: str, reason: str, detail="") -> int:
        if not isinstance(detail, str):
            detail = json.dumps(detail, default=str)
        cur = self.db.execute("INSERT INTO escalations(ts,citizen_id,scheme_id,reason,detail,status) VALUES (?,?,?,?,?,'open')",
                              (time.time(), citizen_id, scheme_id, reason, detail))
        self.db.commit()
        return cur.lastrowid

    def escalations(self, status: Optional[str] = None) -> list[dict]:
        q, a = "SELECT * FROM escalations", ()
        if status:
            q, a = q + " WHERE status=?", (status,)
        return [dict(r) for r in self.db.execute(q + " ORDER BY id DESC", a)]

    def resolve_escalation(self, esc_id: int, resolution: str, operator: str):
        self.db.execute("UPDATE escalations SET status='resolved', resolution=?, resolved_by=?, resolved_at=? WHERE id=?",
                        (resolution, operator, time.time(), esc_id))
        self.db.commit()

    def reset(self):
        for tbl in ("applications", "escalations", "otps", "otp_limits", "registry_corrections"):
            self.db.execute(f"DELETE FROM {tbl}")
        self.db.commit()
        self.registry = copy.deepcopy(REGISTRY)
