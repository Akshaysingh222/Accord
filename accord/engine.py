"""Eligibility engine: a pure, deterministic function of confirmed facts.

Verdict logic (rules are a conjunction):
  * any rule FAILS on a confirmed fact      -> NOT_ELIGIBLE  (true whatever the missing facts are)
  * else any rule is UNKNOWN (missing fact) -> CANNOT_DECIDE (and we name the missing facts)
  * else                                    -> ELIGIBLE
The eval proves the first two claims by enumerating every completion of the missing facts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from accord.model import Outcome, Rule, Scheme, fmt_value


class Verdict(str, Enum):
    ELIGIBLE = "eligible"
    NOT_ELIGIBLE = "not_eligible"
    CANNOT_DECIDE = "cannot_decide"


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    clause: str
    source_url: str
    text: str
    field: str
    value: Any
    outcome: Outcome
    explanation: str


@dataclass(frozen=True)
class Decision:
    scheme_id: str
    verdict: Verdict
    results: tuple[RuleResult, ...]
    missing_facts: tuple[str, ...]          # facts we'd need before we can decide

    @property
    def failed(self) -> list[RuleResult]:
        return [r for r in self.results if r.outcome == Outcome.FAIL]

    @property
    def unknown(self) -> list[RuleResult]:
        return [r for r in self.results if r.outcome == Outcome.UNKNOWN]


Facts = dict[str, Optional[Any]]


def eval_rule(scheme: Scheme, rule: Rule, facts: Facts) -> RuleResult:
    f = scheme.field(rule.field)
    value = facts.get(rule.field)

    def res(outcome, why, missing=None):
        return RuleResult(rule.id, rule.clause, rule.source_url, rule.text, rule.field, value, outcome, why)

    if rule.applies_if is not None:
        cond_field, cond_value = rule.applies_if
        cv = facts.get(cond_field)
        if cv is None:
            return res(Outcome.UNKNOWN,
                       f"Need to know '{scheme.field(cond_field).label}' to tell whether this rule applies.")
        if cv != cond_value:
            return res(Outcome.NOT_APPLICABLE, f"Only applies when {cond_field} = {cond_value}.")
    if value is None:
        return res(Outcome.UNKNOWN, f"'{f.label}' is not confirmed yet.")
    if rule.check(value):
        return res(Outcome.PASS, f"{f.label}: {fmt_value(value, f)}. Meets the rule.")
    return res(Outcome.FAIL, f"{f.label}: {rule.describe_gap(value)}.")


def missing_for(scheme: Scheme, rule: Rule, facts: Facts) -> list[str]:
    out = []
    if rule.applies_if is not None and facts.get(rule.applies_if[0]) is None:
        out.append(rule.applies_if[0])
    if facts.get(rule.field) is None:
        out.append(rule.field)
    return out


def evaluate(scheme: Scheme, facts: Facts) -> Decision:
    results = tuple(eval_rule(scheme, r, facts) for r in scheme.rules)
    missing: list[str] = []
    for rule, rr in zip(scheme.rules, results):
        if rr.outcome == Outcome.UNKNOWN:
            for m in missing_for(scheme, rule, facts):
                if m not in missing:
                    missing.append(m)
    if any(r.outcome == Outcome.FAIL for r in results):
        verdict = Verdict.NOT_ELIGIBLE
    elif any(r.outcome == Outcome.UNKNOWN for r in results):
        verdict = Verdict.CANNOT_DECIDE
    else:
        verdict = Verdict.ELIGIBLE
    return Decision(scheme.id, verdict, results, tuple(missing))
