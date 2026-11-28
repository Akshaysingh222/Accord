"""Typed building blocks for Accord.

Every scheme is a list of single-field Rules over typed Fields.
Rules are pure functions of the facts: no LLM, no randomness.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


class Kind(str, Enum):
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    ENUM = "enum"


class Move(str, Enum):
    """How a person can change a field's value."""
    NONE = "none"        # cannot change (past exam result, citizenship, tax history)
    ANY = "any"          # can change in either direction
    UP_ONLY = "up_only"  # can only increase (e.g. age, by waiting)


class Effort(int, Enum):
    LOW = 1      # e.g. open a bank account, get a certificate
    MEDIUM = 2   # e.g. give up another scholarship
    HIGH = 3     # e.g. change course or institution, family income changes


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: Kind
    question: str                      # what we ask the person
    domain: tuple = ()                 # allowed values for ENUM / BOOL
    move: Move = Move.NONE
    effort: Effort = Effort.HIGH
    why_fixed: str = ""                # shown when move == NONE
    how_to_change: str = ""            # shown when a flip uses this field
    step: float = 1                    # smallest meaningful unit for numbers
    unit: str = ""
    lo: Optional[float] = None         # plausible range (for validation + eval grids)
    hi: Optional[float] = None


class Outcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"        # a needed fact is missing or unconfirmed
    NOT_APPLICABLE = "n/a"     # rule does not apply to this person


@dataclass(frozen=True)
class Rule:
    id: str
    field: str
    clause: str                        # e.g. "CSSS Guidelines §4(v)"
    source_url: str
    text: str                          # plain-language paraphrase of the clause
    check: Callable[[Any], bool]       # value -> passes?
    passing_values: Callable[[Any, Field], list]  # (current value, field) -> nearest passing values
    describe_gap: Callable[[Any], str]            # value -> human explanation of failure
    applies_if: Optional[tuple[str, Any]] = None  # (field, value) condition


@dataclass(frozen=True)
class Scheme:
    id: str
    name: str
    summary: str
    fields: tuple[Field, ...]
    rules: tuple[Rule, ...]
    disclaimer: str = ("Guidance only, not an official decision. "
                       "Check with the scheme's official portal or office before applying.")

    def field(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)


# ---------- rule constructors (keep the logic in one place, easy to audit) ----------

def _fmt(v: Any, f: Field) -> str:
    if v is None:
        return "unknown"
    if f.kind == Kind.INT and f.unit == "₹":
        return inr(v)
    if f.kind == Kind.BOOL:
        return "yes" if v else "no"
    return f"{v}{f.unit}" if f.unit and f.unit != "₹" else str(v)


def at_most(rid, fld, limit, clause, url, text, applies_if=None, unit="₹"):
    def gap(v):
        return f"{_money(v - limit) if unit == '₹' else (v - limit)} above the limit of {_money(limit) if unit == '₹' else limit}"
    return Rule(rid, fld, clause, url, text,
                check=lambda v: v <= limit,
                passing_values=lambda v, f: [limit],
                describe_gap=gap, applies_if=applies_if)


def at_least(rid, fld, limit, clause, url, text, applies_if=None, unit=""):
    return Rule(rid, fld, clause, url, text,
                check=lambda v: v >= limit,
                passing_values=lambda v, f: [limit],
                describe_gap=lambda v: f"{_num(limit - v)}{unit} short of the minimum of {_num(limit)}{unit}",
                applies_if=applies_if)


def strictly_above(rid, fld, limit, clause, url, text, applies_if=None, unit=""):
    return Rule(rid, fld, clause, url, text,
                check=lambda v: v > limit,
                passing_values=lambda v, f: [round(limit + f.step, 6)],
                describe_gap=lambda v: f"at {_num(v)}{unit}, needs to be above {_num(limit)}{unit}",
                applies_if=applies_if)


def between(rid, fld, lo, hi, clause, url, text, applies_if=None, unit=""):
    return Rule(rid, fld, clause, url, text,
                check=lambda v: lo <= v <= hi,
                passing_values=lambda v, f: [lo] if v < lo else [hi],
                describe_gap=lambda v: (f"{_num(lo - v)}{unit} below the minimum of {_num(lo)}{unit}" if v < lo
                                        else f"{_num(v - hi)}{unit} above the maximum of {_num(hi)}{unit}"),
                applies_if=applies_if)


def must_be(rid, fld, allowed, clause, url, text, applies_if=None, labels=None):
    allowed = tuple(allowed)
    def gap(v):
        if labels and v in labels:
            return labels[v]
        return f"is '{v}', must be {' or '.join(map(str, allowed))}"
    return Rule(rid, fld, clause, url, text,
                check=lambda v: v in allowed,
                passing_values=lambda v, f: list(allowed),
                describe_gap=gap, applies_if=applies_if)


def inr(x: float) -> str:
    """Indian digit grouping: 450000 -> ₹4,50,000."""
    n = int(round(x))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return f"{sign}₹{s}"


_money = inr


def _num(x: float) -> str:
    return f"{x:g}" if isinstance(x, float) else str(x)


fmt_value = _fmt
