"""Accord: a benefits agent that explains the "no".   Run:  streamlit run app.py"""
from __future__ import annotations

import json
import os
from datetime import datetime

import streamlit as st

from accord.agent import Accord
from accord.engine import Verdict
from accord.eseva import REGISTRY, ESeva
from accord.extract import Status
from accord.model import Kind, Outcome, fmt_value
from accord.schemes import SCHEMES

st.set_page_config(page_title="Accord · Navgarh benefits agent", page_icon="⚖️", layout="wide")
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA, exist_ok=True)


@st.cache_resource
def get_agent() -> Accord:
    return Accord(ESeva(os.path.join(DATA, "eseva.db")), os.path.join(DATA, "accord.db"))


ag = get_agent()

SAMPLES = {
    "NV-1001": ("nvs", "I'm 19, studying a regular BSc. My family income is 3.08 lakh a year and my income "
                       "certificate is from 2023. I don't get any other scholarship. Applying for the first time."),
    "NV-1002": ("nssc", "I am 34 years old, I live in Navgarh and earn 14,500 per month. I have 78 days of "
                        "registered work. I don't have a bank account. Not a government employee."),
    "NV-1003": ("nvs", "I'm 18, regular BCom student, family income 2.4 lakh, new income certificate. "
                       "No other scholarship. Applying for the first time."),
    "NV-1004": ("nssc", "Age 63, I live in Navgarh, I have 150 days of work and a bank account."),
    "NV-1005": ("nvs", "This is a renewal. Attendance is 71.5%, last year's exam 64%."),
    "NV-1006": ("nssc", "I'm 41, I earn 24,000 per month and I have a bank account."),
    "NV-9999": ("nssc", "I'm 25, I earn 12k a month, I have 100 days of registered work and a bank account."),
}
STATUS_ICON = {Status.VERIFIED: "🟢 verified (registry)", Status.CONFIRMED: "🟢 confirmed by you",
               Status.STATED: "🟡 stated, not verified", Status.NEEDS_CONFIRMATION: "🟠 readers disagree: confirm",
               Status.CONFLICT: "🔴 conflicts with registry", Status.MISSING: "⚪ missing"}
EFFORT = {1: "low effort", 2: "medium effort", 3: "high effort"}

# ---------------- sidebar: operator controls ----------------
with st.sidebar:
    st.title("⚖️ Accord")
    st.caption("Government of Navgarh · e-Seva benefits agent (fictional)")
    people = {cid: f"{cid} · {rec['name']}" for cid, rec in REGISTRY.items()}
    people["NV-9999"] = "NV-9999 · New person (no registry record)"
    cid = st.selectbox("Citizen", list(people), format_func=people.get)
    default_scheme = SAMPLES.get(cid, ("nvs", ""))[0]
    sid = st.selectbox("Scheme", list(SCHEMES), index=list(SCHEMES).index(default_scheme),
                       format_func=lambda s: SCHEMES[s].name)
    st.divider()
    st.subheader("Operator controls")
    paused = st.toggle("⏸ Pause all actions (kill switch)", value=ag.paused)
    if paused != ag.paused:
        ag.set_paused(paused)
    ag.eseva.fail_rate = st.slider("Simulate unreliable e-Seva (timeout rate)", 0.0, 1.0, 0.0, 0.1)
    use_llm = st.toggle("Second reader: LLM", value=bool(os.getenv("ANTHROPIC_API_KEY")),
                        help="Needs ANTHROPIC_API_KEY. Without it, the regex reader works alone and "
                             "everything not in the registry needs your confirmation.")
    if st.button("Reset demo data"):
        ag.eseva.reset()
        st.session_state.clear()
        st.rerun()

scheme = SCHEMES[sid]
key = f"{cid}:{sid}"
st.session_state.setdefault("confirm", {})
confirm = st.session_state["confirm"].setdefault(key, {})

tab_check, tab_apps, tab_audit, tab_rules = st.tabs(["Check & apply", "Applications", "Audit log", "Rulebook"])

# ---------------- main tab ----------------
with tab_check:
    st.header(scheme.name)
    st.caption(scheme.summary)
    statement = st.text_area("Tell Accord about your situation, in your own words",
                             value=SAMPLES.get(cid, ("", ""))[1] if SAMPLES.get(cid, ("",))[0] == sid else "",
                             height=90, key=f"stmt:{key}")
    a = ag.assess(cid, sid, statement, confirmations=confirm, use_llm=use_llm)
    d = a.decision
    rep = a.report

    # ---- verdict ----
    if d.verdict == Verdict.ELIGIBLE:
        st.success("### ✅ You qualify\nEvery rule in the rulebook is met.")
    elif d.verdict == Verdict.CANNOT_DECIDE:
        need = ", ".join(scheme.field(n).label for n in d.missing_facts)
        st.warning(f"### ❔ I can't decide yet\nI won't guess. I need: **{need}**. Confirm below.")
    else:
        st.error("### ✖ You don't qualify yet")
        for r in d.failed:
            st.markdown(f"- **{r.clause}**: {r.explanation}")

    if d.verdict == Verdict.NOT_ELIGIBLE:
        if rep.possible and rep.flips:
            best = rep.flips[0]
            n = len(best.changes)
            st.subheader(f"🔁 The smallest change that flips this to ‘yes’: {n} thing{'s' if n > 1 else ''}")
            for i, c in enumerate(best.changes, 1):
                st.markdown(f"**{i}. {c.sentence(scheme)}**  \n"
                            f"<small>Fixes {', '.join(c.clauses)} · {EFFORT[int(c.effort)]}</small>",
                            unsafe_allow_html=True)
            if best.still_missing:
                st.info("After this, I'd still need: " +
                        ", ".join(scheme.field(m).label for m in best.still_missing))
            if len(rep.flips) > 1:
                with st.expander(f"{len(rep.flips) - 1} other equally small option(s)"):
                    for fl in rep.flips[1:]:
                        st.markdown(" + ".join(c.sentence(scheme) for c in fl.changes))
        elif rep.blockers:
            st.subheader("🔒 No change you can make would fix this")
            for b in rep.blockers:
                st.markdown(f"- **{b.rule.clause}**: {b.rule.explanation} _{b.why_fixed}_")
        if d.missing_facts:
            st.info("Also not confirmed yet: " + ", ".join(scheme.field(m).label for m in d.missing_facts))

    # ---- facts + confirmation (disagreement gate) ----
    st.subheader("What I know, and where it came from")
    rows = []
    for f in scheme.fields:
        fa = a.facts[f.name]
        rows.append({"Fact": f.label, "Value": fmt_value(fa.value, f) if fa.value is not None else "—",
                     "Status": STATUS_ICON[fa.status],
                     "Sources": ", ".join(f"{k}={fmt_value(v, f)}" for k, v in fa.sources.items()) or "—",
                     "Note": fa.note})
    st.dataframe(rows, use_container_width=True, hide_index=True)

    ask = [f for f in scheme.fields
           if a.facts[f.name].status in (Status.STATED, Status.NEEDS_CONFIRMATION, Status.MISSING, Status.CONFLICT)]
    if ask:
        with st.form(f"confirm:{key}"):
            st.markdown("**Confirm or fill in** (only what applies to you):")
            new = {}
            cols = st.columns(2)
            for i, f in enumerate(ask):
                cur = a.facts[f.name]
                with cols[i % 2]:
                    if f.kind == Kind.BOOL:
                        opts = ["—", "yes", "no"]
                        pre = {True: "yes", False: "no"}.get(confirm.get(f.name, cur.value), "—")
                        v = st.selectbox(f.question, opts, index=opts.index(pre), key=f"c:{key}:{f.name}")
                        if v != "—":
                            new[f.name] = (v == "yes")
                    elif f.kind == Kind.ENUM:
                        opts = ["—", *f.domain]
                        pre = confirm.get(f.name, cur.value)
                        v = st.selectbox(f.question, opts, index=opts.index(pre) if pre in opts else 0,
                                         key=f"c:{key}:{f.name}")
                        if v != "—":
                            new[f.name] = v
                    else:
                        pre = confirm.get(f.name, cur.value)
                        v = st.text_input(f.question, value="" if pre is None else str(pre), key=f"c:{key}:{f.name}")
                        if v.strip():
                            try:
                                new[f.name] = int(float(v.replace(",", ""))) if f.kind == Kind.INT else float(v)
                            except ValueError:
                                st.error(f"'{v}' is not a number")
            if st.form_submit_button("Confirm these facts"):
                st.session_state["confirm"][key] = new
                st.rerun()

    # ---- Why? (full decision trace) ----
    with st.expander("🔍 Why? Rule-by-rule trace"):
        for r in d.results:
            icon = {Outcome.PASS: "✅", Outcome.FAIL: "❌", Outcome.UNKNOWN: "❔", Outcome.NOT_APPLICABLE: "➖"}[r.outcome]
            st.markdown(f"{icon} **{r.clause}**: {r.text}  \n<small>{r.explanation}</small>", unsafe_allow_html=True)
        st.caption(f"Decided by deterministic rules (no LLM). Minimal-flip search evaluated {rep.searched} "
                   f"candidate profiles. {scheme.disclaimer}")

    # ---- act: gated filing ----
    st.subheader("File the application on e-Seva")
    for g in a.gates:
        if g.name.startswith("G5"):
            continue
        st.markdown(f"{'✅' if g.passed else '⛔'} **{g.name}**: {g.detail}")
    approved = st.checkbox("I approve Accord filing this application on my behalf. "
                           "I can withdraw it until it is processed.", key=f"ok:{key}",
                           disabled=not a.can_submit)
    if st.button("📨 File application", type="primary", disabled=not (a.can_submit and approved)):
        r = ag.submit(a, approved=approved)
        (st.success if r["ok"] else st.error)(r["message"])
    if not a.can_submit:
        st.caption("Filing stays locked until every gate passes. Accord gives advice on anything, "
                   "but only acts on verified facts.")
    st.caption("⚠️ " + scheme.disclaimer + " Navgarh and its rules are fictional.")

# ---------------- applications ----------------
with tab_apps:
    st.header("Applications on e-Seva")
    c1, c2 = st.columns([1, 3])
    if c1.button("🏛 Run end-of-day processing (e-Seva officer)"):
        done = ag.eseva.process_pending()
        ag.audit.log("eseva_processed", actor="eseva", apps=[(x.app_id, x.status) for x in done])
        st.success(f"Processed {len(done)} application(s).")
    c2.caption("After processing, applications can no longer be withdrawn (RULEBOOK ES-2).")
    apps = ag.eseva.list()
    if not apps:
        st.info("No applications yet.")
    for app in apps:
        cols = st.columns([2, 2, 2, 3, 1])
        cols[0].markdown(f"**{app.app_id}**")
        cols[1].write(f"{app.citizen_id} · {REGISTRY.get(app.citizen_id, {}).get('name', '')}")
        cols[2].write({"submitted": "🕓 submitted", "withdrawn": "↩️ withdrawn", "approved": "✅ approved",
                       "rejected": "❌ rejected"}[app.status])
        cols[3].caption(app.officer_note or datetime.fromtimestamp(app.created_at).strftime("%d %b %H:%M:%S"))
        if app.status == "submitted" and cols[4].button("Undo", key=f"w:{app.app_id}"):
            r = ag.withdraw(app.app_id)
            (st.success if r["ok"] else st.error)(r["message"])
            st.rerun()

# ---------------- audit ----------------
with tab_audit:
    st.header("Audit log")
    st.caption("Every assessment, gate decision, action, timeout and undo, with who did it.")
    rows = [{"time": datetime.fromtimestamp(r["ts"]).strftime("%H:%M:%S"), "actor": r["actor"], "event": r["event"],
             "citizen": r["citizen_id"], "detail": r["detail"]} for r in ag.audit.rows(300)
            if r["event"] != "assess" or st.session_state.get("show_assess")]
    st.checkbox("Show every assessment (noisy)", key="show_assess")
    st.dataframe(rows, use_container_width=True, hide_index=True)

with tab_rules:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "RULEBOOK.md")) as fh:
        st.markdown(fh.read())
