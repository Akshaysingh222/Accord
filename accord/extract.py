"""Perception: turn what a person says (free text) into typed facts, then reconcile with the registry.

Two independent readers:
  * regex_extract : deterministic patterns (always available)
  * llm_extract   : an LLM reading the same text (only if ANTHROPIC_API_KEY is set)
DISAGREEMENT GATE: if the two readers disagree on a fact, we don't pick one -- we ask the person.
Then each fact is reconciled with the Document Registry (registry prevails, RULEBOOK ES-3, but a
conflict is always surfaced, never silently overwritten).
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from accord.model import Field, Kind, Scheme


class Status(str, Enum):
    VERIFIED = "verified"                    # from the Document Registry (agrees with statement or no statement)
    CONFIRMED = "confirmed"                  # person confirmed it explicitly in the UI
    STATED = "stated"                        # person said it, readers agree, not in registry
    NEEDS_CONFIRMATION = "needs_confirmation"  # the two readers disagreed -> ask
    CONFLICT = "conflict"                    # statement disagrees with registry
    MISSING = "missing"


USABLE = {Status.VERIFIED, Status.CONFIRMED, Status.STATED, Status.CONFLICT}


@dataclass
class Fact:
    field: str
    value: Any
    status: Status
    sources: dict = field(default_factory=dict)   # {"registry": v, "regex": v, "llm": v, "person": v}
    note: str = ""


# ---------------- regex reader ----------------

_NUM = r"(\d[\d,]*(?:\.\d+)?)"


def _money(num: str, unit: Optional[str]) -> int:
    x = float(num.replace(",", ""))
    u = (unit or "").lower()
    if u in ("lakh", "lakhs", "lac", "lacs", "l"):
        x *= 100_000
    elif u in ("k", "thousand"):
        x *= 1_000
    elif u in ("crore", "cr"):
        x *= 10_000_000
    return int(round(x))


def regex_extract(text: str) -> dict[str, Any]:
    t = " " + text.lower().replace("rs.", "rs ").replace("₹", " rs ") + " "
    out: dict[str, Any] = {}

    m = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?)[\s-]*old\b", t) or \
        re.search(r"\bage(?:d)?\s*(?:is|:|of)?\s*(\d{1,3})\b", t) or \
        re.search(r"\bi(?:'m| am)\s+(\d{1,3})\b(?!\s*(?:%|days|lakh|k\b|rs))", t)
    if m:
        out["age"] = int(m.group(1))

    for m in re.finditer(r"(monthly|per month|a month|annual|yearly|per year|a year|family|household)?[^.\d]{0,25}"
                         r"(?:income(?!\s*certificate)|earn(?:s|ing)?|salary|make)[^.\d]{0,25}?(?:rs\s*)?" + _NUM +
                         r"\s*(lakhs?|lacs?|l\b|k\b|thousand|crore|cr\b)?([^.]{0,20})", t):
        pre, num, unit, post = m.group(1) or "", m.group(2), m.group(3), m.group(4) or ""
        val = _money(num, unit.strip() if unit else None)
        key = "monthly_income" if re.search(r"month", pre + post) else "family_income"
        out.setdefault(key, val)   # first mention wins

    m = re.search(r"(?:class\s*(?:xii|12)|12th|board)[^%\d]{0,30}" + _NUM + r"\s*%", t)
    if m:
        out["class12_pct"] = float(m.group(1).replace(",", ""))
    m = re.search(r"attendance[^%\d]{0,25}" + _NUM + r"\s*%", t)
    if m:
        out["attendance_pct"] = float(m.group(1))
    m = re.search(r"(?:last|previous)\s+(?:year'?s?\s+|annual\s+|semester\s+)*(?:exam|result)s?[^%\d]{0,25}" + _NUM + r"\s*%", t)
    if m:
        out["last_exam_pct"] = float(m.group(1))
    m = re.search(r"\b(\d{1,3})\s*days?\s*(?:of\s*)?(?:registered\s*)?(?:work|labour|labor)", t)
    if m:
        out["workdays_12m"] = int(m.group(1))
    m = re.search(r"(?:lived|living|domicile[d]?|staying|been)\s+(?:in\s+navgarh\s+)?(?:for\s+)?(\d{1,2})\s*years?", t)
    if m:
        out["domicile_years"] = int(m.group(1))

    if re.search(r"(?:no|don'?t have a|do not have a|without a?)\s*bank account", t):
        out["has_bank_account"] = False
    elif re.search(r"(?:have|has|got) a (?:\w+ )?bank account", t):
        out["has_bank_account"] = True

    if re.search(r"\b(?:distance|correspondence|open university)\b", t):
        out["course_mode"] = "distance" if "correspondence" not in t else "correspondence"
    elif re.search(r"\bregular (?:course|college|student|degree|b\.?\w+)", t):
        out["course_mode"] = "regular"

    if re.search(r"\b(?:no|not getting any|not receiving any|don'?t get any) (?:other )?scholarships?", t):
        out["other_scholarship"] = False
    elif re.search(r"(?:get|getting|receive|receiving|have|already)\s+(?:a |an )?(?:other |another |state )?"
                   r"(?:scholarship|fee waiver|fee reimbursement)", t):
        out["other_scholarship"] = True

    if re.search(r"(?:no|don'?t have an?|do not have an?)\s*income certificate", t):
        out["income_certificate"] = "none"
    elif re.search(r"income certificate[^.]{0,40}(?:expired|old|last year|20(?:1\d|2[0-4]))|"
                   r"(?:expired|old) income certificate", t):
        out["income_certificate"] = "expired"
    elif re.search(r"income certificate[^.]{0,40}(?:new|valid|this year|recent|fresh)|"
                   r"(?:new|valid|recent|fresh) income certificate", t):
        out["income_certificate"] = "valid"

    if re.search(r"(?:not a|no) government (?:employee|job)", t):
        out["govt_employee"] = False
    elif re.search(r"government (?:employee|job|servant)", t):
        out["govt_employee"] = True

    if re.search(r"\brenew(?:al|ing)?\b", t):
        out["applicant_type"] = "renewal"
    elif re.search(r"\b(?:first time|fresh|new application|applying for the first)\b", t):
        out["applicant_type"] = "fresh"

    if re.search(r"(?:live|living|lived|resident|stay|staying|stayed) (?:\w+ )?(?:in )?navgarh", t):
        out["is_resident"] = True
    return out


# ---------------- LLM reader (optional) ----------------

def llm_extract(text: str, fields: list[Field], timeout: float = 20) -> Optional[dict[str, Any]]:
    """Returns None when no LLM is configured or the call fails (the gate then relies on regex + the person)."""
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or os.getenv("ACCORD_LLM", "on") == "off":
        return None
    spec = "\n".join(
        f'- "{f.name}" ({f.kind.value}{", one of " + str(list(f.domain)) if f.kind == Kind.ENUM else ""}): {f.question}'
        for f in fields)
    prompt = ("Read the person's message and extract ONLY facts they explicitly state. "
              "Return a JSON object with these keys; use null when the message does not state it. "
              "Do not guess or infer. Money in rupees as an integer.\n\n"
              f"Keys:\n{spec}\n\nMessage:\n\"\"\"{text}\"\"\"\n\nJSON only:")
    body = json.dumps({"model": os.getenv("ACCORD_MODEL", "claude-haiku-5-5"), "max_tokens": 600,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        raw = "".join(b.get("text", "") for b in data.get("content", []))
        raw = raw[raw.find("{"): raw.rfind("}") + 1]
        parsed = json.loads(raw)
    except Exception:
        return None
    return {k: v for k, v in parsed.items() if v is not None}


# ---------------- validation + reconciliation ----------------

def validate(f: Field, v: Any) -> Optional[Any]:
    """Coerce to the field's type; reject anything outside the domain/range (returns None)."""
    try:
        if f.kind == Kind.BOOL:
            return v if isinstance(v, bool) else None
        if f.kind == Kind.ENUM:
            return v if v in f.domain else None
        if f.kind == Kind.INT:
            v = int(v)
        elif f.kind == Kind.FLOAT:
            v = float(v)
        if (f.lo is not None and v < f.lo) or (f.hi is not None and v > f.hi):
            return None
        return v
    except (TypeError, ValueError):
        return None


def reconcile(scheme: Scheme, statement: str, registry: Optional[dict],
              confirmations: Optional[dict] = None, use_llm: bool = True) -> dict[str, Fact]:
    regex = regex_extract(statement or "")
    llm = llm_extract(statement, list(scheme.fields)) if (use_llm and statement) else None
    reg = (registry or {}).get("facts", {})
    confirmations = confirmations or {}
    facts: dict[str, Fact] = {}

    for f in scheme.fields:
        n = f.name
        src: dict[str, Any] = {}
        rv = validate(f, regex[n]) if n in regex else None
        lv = validate(f, llm[n]) if (llm and n in llm) else None
        gv = validate(f, reg[n]) if n in reg else None
        if rv is not None: src["regex"] = rv
        if lv is not None: src["llm"] = lv
        if gv is not None: src["registry"] = gv

        if n in confirmations and validate(f, confirmations[n]) is not None:
            cv = validate(f, confirmations[n])
            src["person"] = cv
            if gv is not None and cv != gv:
                facts[n] = Fact(n, gv, Status.CONFLICT, src,
                                "You confirmed a different value from the registry. e-Seva uses the registry "
                                "(ES-3), so get the record corrected at an e-Seva centre.")
            else:
                facts[n] = Fact(n, gv if gv is not None else cv,
                                Status.VERIFIED if gv is not None else Status.CONFIRMED, src)
            continue

        stated_vals = {v for k, v in src.items() if k in ("regex", "llm")}
        if len(stated_vals) > 1:
            facts[n] = Fact(n, None, Status.NEEDS_CONFIRMATION, src,
                            "Our two readers understood your message differently. Please confirm.")
            continue
        stated = next(iter(stated_vals)) if stated_vals else None

        if gv is not None:
            if stated is not None and stated != gv:
                facts[n] = Fact(n, gv, Status.CONFLICT, src,
                                "What you said differs from the Document Registry. e-Seva goes by the "
                                "registry (ES-3). Get it corrected at an e-Seva centre if it is wrong.")
            else:
                facts[n] = Fact(n, gv, Status.VERIFIED, src)
        elif stated is not None:
            facts[n] = Fact(n, stated, Status.STATED, src,
                            "From your message only (not in the registry). Please confirm before we submit.")
        else:
            facts[n] = Fact(n, None, Status.MISSING, src)
    return facts


def engine_facts(facts: dict[str, Fact]) -> dict[str, Any]:
    """Only usable facts reach the engine. Unconfirmed or missing facts become None, so the engine says 'cannot decide'."""
    return {n: (fa.value if fa.status in USABLE else None) for n, fa in facts.items()}
