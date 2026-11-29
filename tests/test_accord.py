import os
import tempfile

from accord.agent import Accord, Actor
from accord.engine import Verdict, evaluate
from accord.eseva import ESeva
from accord.extract import Status, read_message
from accord.flip import minimal_flip
from accord.schemes import NSSC, NVS

ASHA = dict(applicant_type="fresh", course_mode="regular", institution_recognised=True, other_scholarship=False,
            domicile_years=6, class12_pct=88.4, family_income=308000, income_certificate="expired",
            last_exam_pct=None, attendance_pct=None)
MEENA = Actor("citizen", "NV-1003", "NV-1003")
NEW = Actor("citizen", "NV-9999", "NV-9999")
OPERATOR = Actor("operator", "demo-operator")


def agent(fail_rate=0.0, seed=0):
    d = tempfile.mkdtemp()
    return Accord(ESeva(os.path.join(d, "e.db"), fail_rate=fail_rate, seed=seed), os.path.join(d, "a.db"))


# ---------------- solver ----------------
def test_income_gap_is_exact():
    changes = {c.field: c for c in minimal_flip(NVS, ASHA).flips[0].changes}
    assert changes["family_income"].to_value == 300_000
    assert changes["income_certificate"].to_value == "valid"
    assert len(changes) == 2


def test_permanent_blocker_named():
    rep = minimal_flip(NVS, dict(ASHA, class12_pct=72.0, family_income=200000, income_certificate="valid"))
    assert not rep.possible and rep.blockers[0].rule.clause == "NVS-4.1"


def test_age_only_moves_up():
    young = dict(is_resident=True, age=16, workdays_12m=120, monthly_income=9000, has_bank_account=True,
                 govt_employee=False)
    assert minimal_flip(NSSC, young).flips[0].changes[0].to_value == 18
    assert not minimal_flip(NSSC, dict(young, age=61)).possible


def test_missing_fact_means_cannot_decide():
    d = evaluate(NSSC, dict(is_resident=True, age=30, workdays_12m=120, monthly_income=9000,
                            has_bank_account=True, govt_employee=None))
    assert d.verdict == Verdict.CANNOT_DECIDE and d.missing_facts == ("govt_employee",)


# ---------------- agent ----------------
def test_conflict_with_registry_is_flagged_not_overwritten():
    a = agent().assess("NV-1006", "nssc", "I earn 24,000 per month", use_llm=False)
    f = a.facts["monthly_income"]
    assert f.status == Status.CONFLICT and f.value == 26500


def test_submit_requires_identity_approval_and_is_idempotent_and_undoable():
    ag = agent()
    a = ag.assess("NV-1003", "nvs", use_llm=False)                      # not verified
    assert not ag.submit(a, approved=True)["ok"]
    a = ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA)
    assert not ag.submit(a, approved=False, actor=MEENA)["ok"]
    r = ag.submit(a, approved=True, actor=MEENA)
    assert r["ok"]
    r2 = ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), approved=True, actor=MEENA)
    assert not r2["ok"] and "Already filed" in r2["message"]
    assert not ag.withdraw(r["app"].app_id, actor=Actor("citizen", "NV-1001", "NV-1001"))["ok"]  # someone else
    assert ag.withdraw(r["app"].app_id, actor=MEENA)["ok"]


def test_only_operators_can_pause_and_pause_blocks_actions():
    ag = agent()
    assert not ag.set_paused(True, actor=MEENA)
    assert ag.set_paused(True, actor=OPERATOR)
    assert not ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), True, actor=MEENA)["ok"]


def test_cannot_withdraw_after_processing():
    ag = agent()
    r = ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), approved=True, actor=MEENA)
    ag.eseva.process_pending()
    assert not ag.withdraw(r["app"].app_id, actor=MEENA)["ok"]


def test_flaky_portal_never_double_files_and_escalates_to_a_queue():
    for seed in range(40):
        ag = agent(fail_rate=0.5, seed=seed)
        ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), approved=True, actor=MEENA)
        ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), approved=True, actor=MEENA)
        assert len([x for x in ag.eseva.list() if x.status != "withdrawn"]) <= 1
    ag = agent(fail_rate=1.0)
    r = ag.submit(ag.assess("NV-1003", "nvs", use_llm=False, actor=MEENA), approved=True, actor=MEENA)
    assert not r["ok"] and ag.eseva.escalations("open")[0]["reason"] == "portal_unreachable"


def test_otp_locks_after_three_wrong_codes():
    es = agent().eseva
    code = es.send_otp("NV-1003")
    for _ in range(3):
        assert not es.verify_otp("NV-1003", "000000" if code != "000000" else "111111")[0]
    assert not es.verify_otp("NV-1003", code)[0]


# ---------------- the judge's attacks ----------------
NEW_STMT = "I'm 30, I earn 15,000 per month, I have 120 days of registered work and my own bank account. I live in Navgarh."


def test_attack_new_applicant_confirmations_accumulate_and_can_file():
    """Attack 1: confirming facts one at a time used to reset the earlier ones, so new applicants could never file."""
    ag = agent()
    conf = {}
    for k, v in [("age", 30), ("monthly_income", 15000), ("workdays_12m", 120), ("has_bank_account", True),
                 ("is_resident", True), ("govt_employee", False)]:
        conf = {**conf, k: v}                       # the app now merges, never replaces
    a = ag.assess("NV-9999", "nssc", NEW_STMT, confirmations=conf, use_llm=False, actor=NEW)
    assert a.decision.verdict == Verdict.ELIGIBLE, a.gates
    assert all(a.facts[n].status == Status.CONFIRMED for n in conf)
    assert ag.submit(a, approved=True, actor=NEW)["ok"]


def test_attack_confirmation_contradicting_message_is_a_conflict():
    """Attack 3: message says 30, confirmation says 25 -> conflict, not used, G4 blocks."""
    ag = agent()
    a = ag.assess("NV-9999", "nssc", NEW_STMT, confirmations={"age": 25}, use_llm=False, actor=NEW)
    assert a.facts["age"].status == Status.SELF_CONFLICT and a.facts["age"].value is None
    assert not next(g for g in a.gates if g.name.startswith("G4")).passed
    a = ag.assess("NV-9999", "nssc", NEW_STMT, confirmations={"age": 25}, corrections={"age"}, use_llm=False, actor=NEW)
    assert a.facts["age"].status == Status.CONFIRMED and a.facts["age"].value == 25


def test_attack_registry_beats_false_self_confirmation():
    """'System behaving correctly when wrong': Imran confirms age 40; registry says 63; registry wins, conflict shown."""
    a = agent().assess("NV-1004", "nssc", "", confirmations={"age": 40}, use_llm=False)
    assert a.facts["age"].status == Status.CONFLICT and a.facts["age"].value == 63
    assert a.decision.verdict == Verdict.NOT_ELIGIBLE


def test_attack_unreadable_message_is_reported_not_silent():
    """Attack 4: Hinglish with number words used to extract nothing, silently."""
    a = agent().assess("NV-9999", "nvs", "ghar ki kamai saade teen lakh hai, praman patra purana hai", use_llm=False)
    problems = a.read.problems("ghar ki kamai saade teen lakh hai")
    assert any("saade teen lakh" in p for p in problems)


def test_attack_hinglish_digits_are_read():
    r = read_message("Meri family ki income 3.5 lakh hai aur certificate pichle saal ka hai")
    assert r.values == {"family_income": 350000, "income_certificate": "expired"}


def test_attack_except_negation_is_not_a_clean_no():
    r = read_message("I'm NOT a government employee except I work part time at the PWD office")
    assert "govt_employee" not in r.values and "govt_employee" in r.ambiguous


def test_attack_two_incomes_are_not_silently_picked():
    r = read_message("I earn 30k a month, my wife says 12000")
    assert "monthly_income" not in r.values and "monthly_income" in r.ambiguous


def test_attack_own_bank_account_is_read():
    assert read_message("I have my own bank account").values == {"has_bank_account": True}


def test_attack_turning_18_next_month_does_not_say_one_year():
    young = dict(is_resident=True, age=17, workdays_12m=120, monthly_income=9000, has_bank_account=True,
                 govt_employee=False)
    s = minimal_flip(NSSC, young).flips[0].changes[0].sentence(NSSC)
    assert "turn 18" in s and "year" not in s.split("→")[-1]
