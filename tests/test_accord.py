import os
import tempfile

from accord.agent import Accord
from accord.engine import Verdict, evaluate
from accord.eseva import ESeva
from accord.extract import Status
from accord.flip import minimal_flip
from accord.schemes import NSSC, NVS

ASHA = dict(applicant_type="fresh", course_mode="regular", institution_recognised=True, other_scholarship=False,
            domicile_years=6, class12_pct=88.4, family_income=308000, income_certificate="expired",
            last_exam_pct=None, attendance_pct=None)


def agent(fail_rate=0.0, seed=0):
    d = tempfile.mkdtemp()
    return Accord(ESeva(os.path.join(d, "e.db"), fail_rate=fail_rate, seed=seed), os.path.join(d, "a.db"))


def test_income_gap_is_exact():
    rep = minimal_flip(NVS, ASHA)
    changes = {c.field: c for c in rep.flips[0].changes}
    assert changes["family_income"].to_value == 300_000
    assert changes["income_certificate"].to_value == "valid"
    assert len(changes) == 2


def test_permanent_blocker_named():
    p = dict(ASHA, class12_pct=72.0, family_income=200000, income_certificate="valid")
    rep = minimal_flip(NVS, p)
    assert not rep.possible and rep.blockers[0].rule.clause == "NVS-4.1"


def test_age_only_moves_up():
    young = dict(is_resident=True, age=16, workdays_12m=120, monthly_income=9000, has_bank_account=True,
                 govt_employee=False)
    assert minimal_flip(NSSC, young).flips[0].changes[0].to_value == 18
    old = dict(young, age=61)
    assert not minimal_flip(NSSC, old).possible


def test_missing_fact_means_cannot_decide():
    p = dict(is_resident=True, age=30, workdays_12m=120, monthly_income=9000, has_bank_account=True,
             govt_employee=None)
    d = evaluate(NSSC, p)
    assert d.verdict == Verdict.CANNOT_DECIDE and d.missing_facts == ("govt_employee",)


def test_conflict_with_registry_is_flagged_not_overwritten():
    a = agent().assess("NV-1006", "nssc", "I earn 24,000 per month", use_llm=False)
    f = a.facts["monthly_income"]
    assert f.status == Status.CONFLICT and f.value == 26500


def test_submit_requires_approval_and_is_idempotent_and_undoable():
    ag = agent()
    a = ag.assess("NV-1003", "nvs", use_llm=False)
    assert not ag.submit(a, approved=False)["ok"]
    r = ag.submit(a, approved=True)
    assert r["ok"]
    r2 = ag.submit(ag.assess("NV-1003", "nvs", use_llm=False), approved=True)
    assert not r2["ok"] and "Already filed" in r2["message"]
    assert ag.withdraw(r["app"].app_id)["ok"]


def test_pause_blocks_actions():
    ag = agent()
    ag.set_paused(True)
    assert not ag.submit(ag.assess("NV-1003", "nvs", use_llm=False), approved=True)["ok"]


def test_cannot_withdraw_after_processing():
    ag = agent()
    r = ag.submit(ag.assess("NV-1003", "nvs", use_llm=False), approved=True)
    ag.eseva.process_pending()
    assert not ag.withdraw(r["app"].app_id)["ok"]


def test_flaky_portal_never_double_files():
    for seed in range(40):
        ag = agent(fail_rate=0.5, seed=seed)
        ag.submit(ag.assess("NV-1003", "nvs", use_llm=False), approved=True)
        ag.submit(ag.assess("NV-1003", "nvs", use_llm=False), approved=True)
        assert len([x for x in ag.eseva.list() if x.status != "withdrawn"]) <= 1
