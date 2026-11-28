"""Minimal flip: for a "no", find the smallest set of changes that would turn it into a "yes".

"Smallest" means, in order:
  1. fewest facts changed
  2. lowest total effort (LOW=1, MEDIUM=2, HIGH=3)
  3. smallest numeric distance (e.g. exactly the ₹ amount over the limit, no more)
Only facts a person can actually change are considered (Field.move). Facts like a
past exam result, citizenship or tax history are reported as permanent blockers.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
from typing import Any, Optional

from accord.engine import Decision, Facts, RuleResult, Verdict, evaluate
from accord.model import Effort, Field, Kind, Move, Outcome, Scheme, fmt_value


@dataclass(frozen=True)
class Change:
    field: str
    label: str
    from_value: Any
    to_value: Any
    effort: Effort
    how_to_change: str
    reason: str          # which rule(s) this fixes and by how much
    clauses: tuple[str, ...]

    def sentence(self, scheme: Scheme) -> str:
        f = scheme.field(self.field)
        delta = (self.to_value - self.from_value
                 if f.kind in (Kind.INT, Kind.FLOAT) and self.from_value is not None else None)
        if isinstance(delta, float):
            delta = round(delta, 2)
        how = self.how_to_change.format(
            to=fmt_value(self.to_value, f), from_=fmt_value(self.from_value, f),
            delta=delta, delta_fmt=fmt_value(abs(delta), f) if delta is not None else "")
        if f.kind == Kind.BOOL or f.kind == Kind.ENUM:
            return how
        return f"{self.label}: {fmt_value(self.from_value, f)} → {fmt_value(self.to_value, f)}. {how}"


@dataclass(frozen=True)
class Flip:
    changes: tuple[Change, ...]
    total_effort: int
    distance: float
    verdict_after: Verdict
    still_missing: tuple[str, ...]


@dataclass(frozen=True)
class Blocker:
    rule: RuleResult
    why_fixed: str


@dataclass(frozen=True)
class FlipReport:
    decision: Decision
    possible: bool
    flips: tuple[Flip, ...]          # all minimal flips (same size + effort), best first
    blockers: tuple[Blocker, ...]    # failing rules nobody can change
    searched: int                    # how many candidate profiles we evaluated (shown in "Why?")


def _candidates(scheme: Scheme, f: Field, current: Any, facts: Facts) -> list[Any]:
    """Values this field could move to that satisfy at least one failing rule on it."""
    if f.move == Move.NONE:
        return []
    vals: list[Any] = []
    for rule in scheme.rules:
        if rule.field == f.name:
            for v in rule.passing_values(current, f):
                if v not in vals:
                    vals.append(v)
        if rule.applies_if and rule.applies_if[0] == f.name:  # changing a condition field
            for v in f.domain:
                if v not in vals:
                    vals.append(v)
    if f.kind in (Kind.ENUM, Kind.BOOL):
        vals = [v for v in vals if v in f.domain]
    if f.move == Move.UP_ONLY and current is not None:
        vals = [v for v in vals if v > current]
    return [v for v in vals if v != current]


def _distance(f: Field, a: Any, b: Any) -> float:
    if f.kind in (Kind.INT, Kind.FLOAT) and a is not None:
        return abs(b - a) / (f.step or 1)
    return 0.0


def minimal_flip(scheme: Scheme, facts: Facts, max_changes: Optional[int] = None) -> FlipReport:
    decision = evaluate(scheme, facts)
    if decision.verdict != Verdict.NOT_ELIGIBLE:
        return FlipReport(decision, decision.verdict == Verdict.ELIGIBLE, (), (), 0)

    failing = decision.failed
    rules_by_id = {r.id: r for r in scheme.rules}

    # Fields that could fix a failing rule: the rule's own field, or its condition field.
    cand_fields: list[str] = []
    blockers: list[Blocker] = []
    for rr in failing:
        rule = rules_by_id[rr.rule_id]
        options = [rule.field] + ([rule.applies_if[0]] if rule.applies_if else [])
        movable = [o for o in options
                   if _candidates(scheme, scheme.field(o), facts.get(o), facts)]
        if not movable:
            f = scheme.field(rule.field)
            blockers.append(Blocker(rr, f.why_fixed or "This can't be changed."))
        for o in movable:
            if o not in cand_fields:
                cand_fields.append(o)

    searched = 0
    if blockers:
        return FlipReport(decision, False, (), tuple(blockers), searched)

    limit = len(cand_fields) if max_changes is None else min(max_changes, len(cand_fields))
    for size in range(1, limit + 1):
        found: list[Flip] = []
        for combo in combinations(cand_fields, size):
            value_lists = [_candidates(scheme, scheme.field(n), facts.get(n), facts) for n in combo]
            for values in product(*value_lists):
                trial = dict(facts)
                trial.update(dict(zip(combo, values)))
                searched += 1
                after = evaluate(scheme, trial)
                if after.verdict == Verdict.NOT_ELIGIBLE:
                    continue
                changes = []
                for name, new in zip(combo, values):
                    f = scheme.field(name)
                    fixed = [rr for rr in failing if rr.field == name or
                             (rules_by_id[rr.rule_id].applies_if or (None,))[0] == name]
                    changes.append(Change(
                        field=name, label=f.label, from_value=facts.get(name), to_value=new,
                        effort=f.effort, how_to_change=f.how_to_change,
                        reason="; ".join(rr.explanation for rr in fixed),
                        clauses=tuple(dict.fromkeys(rr.clause for rr in fixed))))
                found.append(Flip(
                    changes=tuple(changes),
                    total_effort=sum(int(c.effort) for c in changes),
                    distance=sum(_distance(scheme.field(c.field), c.from_value, c.to_value) for c in changes),
                    verdict_after=after.verdict,
                    still_missing=after.missing_facts))
        if found:
            best_effort = min(fl.total_effort for fl in found)
            best = sorted([fl for fl in found if fl.total_effort == best_effort], key=lambda fl: fl.distance)
            return FlipReport(decision, True, tuple(best), (), searched)

    return FlipReport(decision, False, (), (), searched)
