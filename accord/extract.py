"""Perception: turn what a person says (free text) into typed facts, then reconcile with the registry.

Two independent readers:
  * regex_extract : deterministic patterns (always available)
  * llm_extract   : an LLM reading the same text (only if ANTHROPIC_API_KEY is set)
DISAGREEMENT GATE: if the two readers disagree on a fact, we don't pick one -- we ask the person.
Then each fact is reconciled with the Document Registry (registry prevails, RULEBOOK ES-3, but a
conflict is always surfaced, never silently overwritten).
"""
from __future__ import annotations

import datetime
import hashlib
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
    CONFLICT = "conflict"                    # statement or confirmation disagrees with registry (registry used)
    SELF_CONFLICT = "self_conflict"          # person's confirmation disagrees with their own message -> not used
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

_NUM = r"(\d+(?:,\d+)*(?:\.\d+)?)"
_UNIT = r"(lakhs?|lacs?|lakh|l\b|k\b|thousand|hazaar|hazar|crore|cr\b)"
# words that make a yes/no statement unreliable ("not a govt employee EXCEPT I work part-time at PWD")
HEDGE = re.compile(r"\b(?:except|but|however|though|although|part[- ]?time|sometimes|maybe|not sure|i think|"
                   r"lekin|magar|shayad)\b")
NEG = r"(?:no|not|don'?t|do not|doesn'?t|without|nahi|nahin|nhi)"


def _money(num: str, unit: Optional[str]) -> int:
    x = float(num.replace(",", ""))
    u = (unit or "").lower()
    if u.startswith("lakh") or u.startswith("lac") or u == "l":
        x *= 100_000
    elif u in ("k", "thousand", "hazaar", "hazar"):
        x *= 1_000
    elif u in ("crore", "cr"):
        x *= 10_000_000
    return int(round(x))


@dataclass
class Reading:
    """What the rule-based reader got out of a message, including what it could NOT use."""
    values: dict[str, Any]
    ambiguous: dict[str, str]      # field -> why we refused to pick a value
    unread: list[str]              # numbers in the message we couldn't attach to any fact

    @property
    def understood_anything(self) -> bool:
        return bool(self.values or self.ambiguous)


def read_message(text: str) -> Reading:
    t = " " + (text or "").lower().replace("rs.", "rs ").replace("₹", " rs ").replace("\n", ". ") + " "
    vals: dict[str, list] = {}
    amb: dict[str, str] = {}
    used: list[tuple[int, int]] = []
    bounds = [0] + [m.end() for m in re.finditer(r"[!?;]|\.(?!\d)", t)] + [len(t)]

    def sentence(pos: int) -> str:
        for a, b in zip(bounds, bounds[1:]):
            if a <= pos < b:
                return t[a:b]
        return t

    def put(fld, value, span, hedged_ok=True):
        used.append(span)
        if not hedged_ok and HEDGE.search(sentence(span[0])):
            amb[fld] = f'"{sentence(span[0]).strip()}" is qualified (except/but/part-time…), so I won\'t read it as a clear yes or no'
            return
        vals.setdefault(fld, [])
        if value not in vals[fld]:
            vals[fld].append(value)

    # ---- age (English + Hinglish) ----
    for pat in (r"\b(\d{1,3})\s*(?:years?|yrs?)[\s-]*old\b", r"\bage(?:d)?\s*(?:is|:|of)?\s*(\d{1,3})\b",
                r"\bi(?:'m| am)\s+(\d{1,3})\b(?!\s*(?:%|days?|lakh|k\b|rs|years? (?:in|of)))",
                r"\b(?:umar|umr)\s*(?:hai\s*)?(\d{1,3})\b", r"\b(\d{1,3})\s*(?:saal|sal)\s*(?:ka|ki|ke)\s*(?:hoon|hu|hun|hai)"):
        for m in re.finditer(pat, t):
            put("age", int(m.group(1)), m.span())
    for m in re.finditer(r"turning\s+\d{1,3}", t):       # "turning 18 next month" is about the future, not a 2nd age
        used.append(m.span())

    # ---- percentages / days / years ----
    for m in re.finditer(r"(?:class\s*(?:xii|12)|12th|board)[^%\d]{0,30}" + _NUM + r"\s*%", t):
        put("class12_pct", float(m.group(1).replace(",", "")), m.span())
    for m in re.finditer(r"attendance[^%\d]{0,25}" + _NUM + r"\s*%", t):
        put("attendance_pct", float(m.group(1)), m.span())
    for m in re.finditer(r"(?:last|previous|pichle)\s+(?:year'?s?\s+|annual\s+|semester\s+|saal\s+(?:ka|ke)\s+)*"
                         r"(?:exam|result|pariksha)s?[^%\d]{0,25}" + _NUM + r"\s*%", t):
        put("last_exam_pct", float(m.group(1)), m.span())
    for m in re.finditer(r"\b(\d{1,3})\s*(?:days?|din)\s*(?:of\s*|ka\s*|ki\s*)?(?:registered\s*)?(?:work|labour|labor|kaam)", t):
        put("workdays_12m", int(m.group(1)), m.span())
    for m in re.finditer(r"(?:lived|living|domicile[d]?|staying|stayed|been|reh(?:te|ta|ti|))\s+(?:in\s+navgarh\s+)?"
                         r"(?:for\s+)?(\d{1,2})\s*(?:years?|saal)", t):
        put("domicile_years", int(m.group(1)), m.span())
    for m in re.finditer(r"(\d{1,2})\s*(?:years?|saal)\s*(?:se\s*)?navgarh", t):
        put("domicile_years", int(m.group(1)), m.span())

    # ---- income: every amount in an income sentence counts; two different amounts = ambiguous ----
    seen_sentences = set()
    for m in re.finditer(r"(?:income(?!\s*certificate)|earn(?:s|ing)?|salary|make|kamai|kamaai|aamdani|aay\b|tankhwah)", t):
        s0 = next(a for a, b in zip(bounds, bounds[1:]) if a <= m.start() < b)
        if s0 in seen_sentences:
            continue
        seen_sentences.add(s0)
        s1 = next(b for a, b in zip(bounds, bounds[1:]) if a == s0)
        sent = t[s0:s1]
        monthly = bool(re.search(r"month|mahin|mahine|per month|monthly", sent))
        fld = "monthly_income" if monthly else "family_income"
        for mm in re.finditer(r"(?:rs\s*)?" + _NUM + r"\s*" + _UNIT + r"?", sent):
            a, b = s0 + mm.start(), s0 + mm.end()
            if any(u0 <= a < u1 for u0, u1 in used):
                continue
            tail = t[b:b + 8]
            if re.match(r"\s*(?:%|days?|yrs?|years?|saal|din)", tail):
                continue
            if re.fullmatch(r"(?:19|20)\d\d", mm.group(1)) and not mm.group(2):   # a year, not money
                continue
            put(fld, _money(mm.group(1), mm.group(2)), (a, b))

    # ---- yes/no facts (hedges make them ambiguous) ----
    for m in re.finditer(NEG + r"\s+(?:\w+\s+){0,3}bank (?:account|khata)|bank (?:account|khata)\s+" + NEG, t):
        put("has_bank_account", False, m.span(), hedged_ok=False)
    for m in re.finditer(r"(?:have|has|got|having|with|and|opened|also)\s+(?:a|an|my|my own|own|a\s+\w+)?\s*(?:own\s+)?bank account|"
                         r"bank account (?:in my (?:own )?name|hai)|own bank account", t):
        if not re.search(NEG + r"\s+(?:\w+\s+){0,3}$", t[max(0, m.start() - 30):m.start()]):
            put("has_bank_account", True, m.span(), hedged_ok=False)

    if re.search(r"\b(?:distance|correspondence|open university)\b", t):
        put("course_mode", "correspondence" if "correspondence" in t else "distance", (0, 0))
    elif re.search(r"\bregular (?:course|college|student|degree|b\.?\w+)", t):
        put("course_mode", "regular", (0, 0))

    for m in re.finditer(r"\b(?:no|not getting any|not receiving any|don'?t get any)\s+(?:other\s+)?scholarships?", t):
        put("other_scholarship", False, m.span(), hedged_ok=False)
    for m in re.finditer(r"(?:get|getting|receive|receiving|have|already)\s+(?:a |an )?(?:other |another |state )?"
                         r"(?:scholarship|fee waiver|fee reimbursement)", t):
        put("other_scholarship", True, m.span(), hedged_ok=False)

    cert = r"(?:income certificate|(?:aay )?praman patra|certificate)"
    this_year = datetime.date.today().year
    m = re.search(NEG + r"\s+(?:\w+\s+){0,3}income certificate|income certificate\s+" + NEG, t)
    if m:
        put("income_certificate", "none", m.span())
    else:
        # A year alone decides only when it is unambiguous: 2+ calendar years ago is certainly older than
        # 12 months; "last year" / "pichle saal" / "old" could be 3 months or 23 months -> unclear, ask.
        my = re.search(cert + r"[^.]{0,40}?\b((?:19|20)\d\d)\b", t)
        vague = (re.search(cert + r"[^.]{0,40}(?:last year|pichle saal|pichhle saal|old|purana|purani)", t)
                 or re.search(r"(?:old|purana|purani) " + cert, t))
        clear_expired = (re.search(cert + r"[^.]{0,40}(?:expired|over a year old|more than a year old)", t)
                         or re.search(r"expired " + cert, t))
        fresh = (re.search(cert + r"[^.]{0,40}(?:\bnew\b|valid|this year|recent|fresh|is saal)", t)
                 or re.search(r"(?:new|valid|recent|fresh) " + cert, t))
        if clear_expired:
            put("income_certificate", "expired", clear_expired.span())
        elif my and int(my.group(1)) <= this_year - 2:
            put("income_certificate", "expired", my.span())
        elif my and int(my.group(1)) == this_year - 1 or vague:
            span = (my or vague).span()
            used.append(span)
            amb["income_certificate"] = ("the certificate's date isn't precise enough (" +
                                         t[span[0]:span[1]].strip() + "). It is only valid if issued in the last 12 months")
        elif fresh or (my and int(my.group(1)) == this_year):
            put("income_certificate", "valid", (fresh or my).span())

    for m in re.finditer(r"(?:not a|no|not)\s+(?:a\s+)?(?:government|govt|sarkari)\s+(?:employee|job|naukri|servant)|"
                         r"(?:government|govt|sarkari)\s+(?:employee|job|naukri)\s+(?:nahi|nahin|nhi)", t):
        put("govt_employee", False, m.span(), hedged_ok=False)
    for m in re.finditer(r"(?:government|govt|sarkari)\s+(?:employee|job|servant|naukri)|\b(?:pwd|psu)\b", t):
        if not any(u0 <= m.start() < u1 for u0, u1 in used):
            put("govt_employee", True, m.span(), hedged_ok=False)

    if re.search(r"\brenew(?:al|ing)?\b", t):
        put("applicant_type", "renewal", (0, 0))
    elif re.search(r"\b(?:first time|fresh|new application|applying for the first|pehli baar)\b", t):
        put("applicant_type", "fresh", (0, 0))
    m = re.search(r"(?:live|living|lived|resident|stay|staying|stayed|rehta|rehti|rehte)\s+(?:\w+\s+)?(?:in\s+)?navgarh|"
                  r"navgarh\s+(?:mein|me)\s+(?:rehta|rehti|rehte)", t)
    if m:
        put("is_resident", True, m.span())

    out: dict[str, Any] = {}
    for fld, vs in vals.items():
        if fld in amb:
            continue
        if len(vs) > 1:
            amb[fld] = "your message mentions " + " and ".join(str(v) for v in vs) + ", so I won't pick one"
        else:
            out[fld] = vs[0]

    unread = []
    for m in re.finditer(r"\d+(?:,\d+)*(?:\.\d+)?(?:\s*(?:lakhs?|lacs?|k\b|thousand|%))?", t):
        if any(u0 <= m.start() < u1 for u0, u1 in used):
            continue
        before = t[max(0, m.start() - 8):m.start()]
        if re.search(r"(?:class\s*|xii|bsc|b\.?com|ba)\s*$", before) or re.match(r"12th", t[m.start():m.start() + 4]):
            continue
        if re.fullmatch(r"(?:19|20)\d\d", m.group(0)):
            continue
        unread.append(m.group(0).strip())
    for m in re.finditer(r"\b(?:ek|do|teen|char|chaar|paanch|saade|sadhe|dedh|dhai|one|two|three|four|five|six|"
                         r"seven|eight|nine|ten|twenty|thirty|fifty)\b[\w\s]{0,12}?\b(?:lakh|lac|hazaar|hazar|thousand|"
                         r"saal|years?|din|days?)\b", t):
        unread.append(m.group(0).strip())     # numbers written as words: we don't guess them
    return Reading(out, amb, unread)


def regex_extract(text: str) -> dict[str, Any]:
    return read_message(text).values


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


@dataclass
class ReadReport:
    """How well we understood the message. Shown to the person so a failed read is never silent."""
    reading: Reading
    llm_available: bool
    llm_used: bool
    llm_failed: bool

    def problems(self, statement: str) -> list[str]:
        out = []
        if statement.strip() and not self.reading.understood_anything and not self.llm_used:
            out.append("I couldn't understand your message, so nothing from it was used. "
                       "The rule-based reader only understands simple English and some Hinglish. "
                       "Please fill in the facts below, or ask an e-Seva operator for help.")
        if self.reading.unread:
            out.append("I saw " + ", ".join(f'"{u}"' for u in self.reading.unread[:5]) +
                       " but couldn't tell what it refers to, so I didn't use it.")
        if self.llm_failed:
            out.append("The LLM reader didn't respond, so only the rule-based reader was used.")
        return out


def message_id(statement: str) -> str:
    """Stable id for a message, so confirmations and corrections are tied to the text they were made against."""
    norm = " ".join((statement or "").lower().split())
    return hashlib.sha1(norm.encode()).hexdigest()[:12]


def _conf(entry, current_msg):
    """Confirmation entries are {'value': v, 'msg': id}; a bare value means 'made against the current message'."""
    if isinstance(entry, dict) and "value" in entry:
        return entry["value"], entry.get("msg", current_msg)
    return entry, current_msg


def reconcile(scheme: Scheme, statement: str, registry: Optional[dict],
              confirmations: Optional[dict] = None, use_llm: bool = True,
              corrections=None, overrides: Optional[dict] = None) -> tuple[dict[str, Fact], ReadReport]:
    reading = read_message(statement or "")
    regex, ambiguous = reading.values, reading.ambiguous
    llm_available = bool(os.getenv("ANTHROPIC_API_KEY")) and os.getenv("ACCORD_LLM", "on") != "off"
    llm = llm_extract(statement, list(scheme.fields)) if (use_llm and llm_available and statement) else None
    report = ReadReport(reading, llm_available, llm is not None,
                        bool(use_llm and llm_available and statement and llm is None))
    reg = (registry or {}).get("facts", {})
    confirmations = confirmations or {}
    msg = message_id(statement)
    # a correction tick counts only for the message it was ticked on
    if isinstance(corrections, dict):
        corrections = {n for n, m in corrections.items() if m == msg}
    corrections = set(corrections or ())
    overrides = overrides or {}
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
        stated_vals = {v for k, v in src.items() if k in ("regex", "llm")}
        stated = next(iter(stated_vals)) if len(stated_vals) == 1 and n not in ambiguous else None

        if n in overrides:            # an e-Seva operator corrected this fact, with a note (highest authority)
            ov = overrides[n]
            src["operator"] = ov["value"]
            facts[n] = Fact(n, ov["value"], Status.VERIFIED, src,
                            f"Set by operator {ov['operator']}: {ov['note']}")
            continue

        cv_raw, cmsg = _conf(confirmations[n], msg) if n in confirmations else (None, None)
        cv = validate(f, cv_raw) if cv_raw is not None else None
        if cv is not None:
            src["person"] = cv
            same_msg = cmsg == msg
            if gv is not None and cv != gv:
                facts[n] = Fact(n, gv, Status.CONFLICT, src,
                                "You confirmed a different value from the registry. e-Seva uses the registry "
                                "(ES-3). Request a correction if the record is wrong.")
            elif n in ambiguous and not same_msg:
                facts[n] = Fact(n, None, Status.SELF_CONFLICT, src,
                                f"You confirmed {cv} for an earlier version of your message, but the new message is "
                                f"unclear ({ambiguous[n]}). Confirm it again for this message. Until then it is not used.")
            elif stated is not None and cv != stated and n not in corrections:
                facts[n] = Fact(n, None, Status.SELF_CONFLICT, src,
                                f"Your confirmation ({cv}) differs from your message ({stated}). If the confirmation is "
                                "right, tick “I'm correcting what I wrote”. Until then this fact is not used.")
            else:
                facts[n] = Fact(n, gv if gv is not None else cv,
                                Status.VERIFIED if gv is not None else Status.CONFIRMED, src,
                                "Corrected by you for this message." if (stated is not None and cv != stated) else "")
            continue

        if n in ambiguous and gv is None:
            facts[n] = Fact(n, None, Status.NEEDS_CONFIRMATION, src, "Unclear: " + ambiguous[n] + ". Please confirm.")
            continue
        if len(stated_vals) > 1:
            facts[n] = Fact(n, None, Status.NEEDS_CONFIRMATION, src,
                            "Our two readers understood your message differently. Please confirm.")
            continue

        if gv is not None:
            if stated is not None and stated != gv:
                facts[n] = Fact(n, gv, Status.CONFLICT, src,
                                "What you said differs from the Document Registry. e-Seva goes by the "
                                "registry (ES-3). Request a correction if the record is wrong.")
            else:
                facts[n] = Fact(n, gv, Status.VERIFIED, src,
                                ("Your message was unclear here (" + ambiguous[n] + "); the registry value is used.")
                                if n in ambiguous else "")
        elif stated is not None:
            facts[n] = Fact(n, stated, Status.STATED, src,
                            "From your message only (not in the registry). Please confirm before filing.")
        else:
            facts[n] = Fact(n, None, Status.MISSING, src)
    return facts, report


def engine_facts(facts: dict[str, Fact]) -> dict[str, Any]:
    """Only usable facts reach the engine. Unconfirmed or missing facts become None, so the engine says 'cannot decide'."""
    return {n: (fa.value if fa.status in USABLE else None) for n, fa in facts.items()}
