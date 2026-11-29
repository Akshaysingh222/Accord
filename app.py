"""Accord: a benefits agent that explains the "no".   Run:  streamlit run app.py"""
from __future__ import annotations

import html
import os
from datetime import datetime

import streamlit as st

from accord.agent import Accord
from accord.engine import Verdict
from accord.eseva import REGISTRY, ESeva
from accord.extract import Status
from accord.model import Kind, Outcome, fmt_value
from accord.schemes import SCHEMES

st.set_page_config(page_title="Accord | Navgarh e-Seva", layout="wide")
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

# ----------------------------------------------------------------- styling
CSS = """
<style>
:root{
  --bg:#0f1216; --panel:#151a20; --panel2:#1b2129; --line:#262d37; --text:#e7eaee; --muted:#8b95a3;
  --green:#2fa36b; --green-bg:rgba(47,163,107,.12); --amber:#d29a2f; --amber-bg:rgba(210,154,47,.12);
  --red:#d9534f; --red-bg:rgba(217,83,79,.12); --blue:#4c8dd6; --blue-bg:rgba(76,141,214,.12);
}
/* trim Streamlit's default top whitespace; hide the owner toolbar (Share/star/edit) */
header[data-testid="stHeader"]{background:transparent;height:2rem;}
[data-testid="stToolbar"], [data-testid="stDecoration"]{display:none !important;}
.block-container, [data-testid="stMainBlockContainer"]{padding-top:1.5rem !important;padding-bottom:3rem !important;max-width:1180px;}
[data-testid="stSidebarHeader"]{height:auto !important;min-height:0 !important;padding:.4rem .75rem 0 !important;}
[data-testid="stSidebarUserContent"]{padding-top:0 !important;}
h1,h2,h3{letter-spacing:-.01em;}

/* masthead */
.mast{display:flex;justify-content:space-between;align-items:center;border:1px solid var(--line);
  background:linear-gradient(90deg,var(--panel) 0%,var(--panel2) 100%);border-radius:10px;padding:14px 20px;margin-bottom:18px;}
.mast .org{font-size:.72rem;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);}
.mast .title{font-size:1.35rem;font-weight:650;color:var(--text);margin-top:2px;}
.mast .sub{font-size:.85rem;color:var(--muted);margin-top:2px;}
.mast .who{text-align:right;}
.mast .who .name{font-weight:600;color:var(--text);}
.mast .who .id{font-size:.8rem;color:var(--muted);font-family:ui-monospace,Menlo,monospace;}

/* section label */
.lbl{font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:22px 0 8px;font-weight:600;}

/* verdict card */
.verdict{border:1px solid var(--line);border-left:4px solid var(--c);background:var(--cbg);border-radius:8px;padding:16px 20px;margin:14px 0 6px;}
.verdict .tag{display:inline-block;font-size:.7rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--c);}
.verdict .head{font-size:1.25rem;font-weight:650;color:var(--text);margin:4px 0 6px;}
.verdict ul{margin:6px 0 0 0;padding-left:0;list-style:none;}
.verdict li{padding:6px 0;border-top:1px solid rgba(255,255,255,.05);color:var(--text);font-size:.95rem;}
.verdict li:first-child{border-top:none;}

/* chips + pills */
.chip{display:inline-block;font-family:ui-monospace,Menlo,monospace;font-size:.75rem;padding:1px 7px;border-radius:4px;
  border:1px solid var(--line);background:var(--panel2);color:var(--text);margin-right:6px;}
.pill{display:inline-block;font-size:.72rem;font-weight:600;padding:2px 9px;border-radius:999px;white-space:nowrap;
  color:var(--c);background:var(--cbg);border:1px solid var(--c);}
.g{--c:var(--green);--cbg:var(--green-bg);} .a{--c:var(--amber);--cbg:var(--amber-bg);}
.r{--c:var(--red);--cbg:var(--red-bg);} .b{--c:var(--blue);--cbg:var(--blue-bg);} .n{--c:var(--muted);--cbg:transparent;}

/* flip steps */
.steps{border:1px solid var(--line);border-radius:8px;overflow:hidden;}
.step{display:flex;gap:14px;padding:14px 18px;border-top:1px solid var(--line);background:var(--panel);}
.step:first-child{border-top:none;}
.step .num{flex:0 0 26px;height:26px;border-radius:50%;background:var(--green-bg);border:1px solid var(--green);
  color:var(--green);font-weight:700;font-size:.8rem;display:flex;align-items:center;justify-content:center;}
.step .body{flex:1;color:var(--text);font-size:.95rem;line-height:1.45;}
.step .meta{margin-top:6px;font-size:.78rem;color:var(--muted);}

/* tables */
table.t{width:100%;border-collapse:collapse;font-size:.88rem;border:1px solid var(--line);border-radius:8px;overflow:hidden;}
table.t th{text-align:left;font-weight:600;color:var(--muted);font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;
  background:var(--panel2);padding:9px 12px;border-bottom:1px solid var(--line);}
table.t td{padding:9px 12px;border-bottom:1px solid var(--line);color:var(--text);vertical-align:top;}
table.t tr:last-child td{border-bottom:none;}
table.t td.muted{color:var(--muted);font-size:.8rem;}

/* gates */
.gate{display:flex;align-items:center;gap:14px;padding:10px 14px;border:1px solid var(--line);border-left:4px solid var(--c);
  background:var(--cbg);border-radius:6px;margin-bottom:6px;}
.gate .gid{font-family:ui-monospace,Menlo,monospace;font-size:.78rem;color:var(--c);font-weight:700;width:28px;}
.gate .gname{font-weight:600;color:var(--text);width:170px;}
.gate .gdet{color:var(--muted);font-size:.88rem;flex:1;}
.gate .gstate{font-size:.7rem;font-weight:700;letter-spacing:.1em;color:var(--c);}

/* trace */
.tr{display:flex;gap:12px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--line);}
.tr:last-child{border-bottom:none;}
.tr .rt{flex:1;color:var(--text);font-size:.9rem;} .tr .rt small{color:var(--muted);}

.note{color:var(--muted);font-size:.8rem;margin-top:10px;}
.brand{font-size:2.3rem;font-weight:800;letter-spacing:.04em;line-height:1.1;color:var(--text);}
.brand span{color:var(--green);}
.brandsub{font-size:.85rem;color:var(--muted);margin:4px 0 10px;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape(str(x))


def md(s: str):
    st.markdown(s, unsafe_allow_html=True)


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
STATUS_PILL = {
    Status.VERIFIED: ("g", "Verified · registry"), Status.CONFIRMED: ("g", "Confirmed by you"),
    Status.STATED: ("a", "Stated · unverified"), Status.NEEDS_CONFIRMATION: ("a", "Readers disagree"),
    Status.CONFLICT: ("r", "Conflicts with registry"), Status.MISSING: ("n", "Missing"),
}
OUTCOME_PILL = {Outcome.PASS: ("g", "PASS"), Outcome.FAIL: ("r", "FAIL"),
                Outcome.UNKNOWN: ("a", "UNKNOWN"), Outcome.NOT_APPLICABLE: ("n", "N/A")}
EFFORT = {1: ("g", "Low effort"), 2: ("a", "Medium effort"), 3: ("r", "High effort")}
APP_PILL = {"submitted": ("b", "Submitted"), "withdrawn": ("n", "Withdrawn"),
            "approved": ("g", "Approved"), "rejected": ("r", "Rejected")}


def pill(cls_label) -> str:
    cls, label = cls_label
    return f'<span class="pill {cls}">{esc(label)}</span>'


# ----------------------------------------------------------------- sidebar
with st.sidebar:
    md('<div class="brand">ACC<span>O</span>RD</div>'
       '<div class="brandsub">Benefits agent for Navgarh e-Seva</div>')
    people = {cid: f"{cid}  ·  {rec['name']}" for cid, rec in REGISTRY.items()}
    people["NV-9999"] = "NV-9999  ·  New applicant (no record)"
    cid = st.selectbox("Citizen", list(people), format_func=people.get)
    default_scheme = SAMPLES.get(cid, ("nvs", ""))[0]
    sid = st.selectbox("Scheme", list(SCHEMES), index=list(SCHEMES).index(default_scheme),
                       format_func=lambda s: SCHEMES[s].name)
    st.divider()
    md('<div class="lbl" style="margin-top:0">Operator controls</div>')
    paused = st.toggle("Pause all actions", value=ag.paused, help="Kill switch. Blocks every filing immediately.")
    if paused != ag.paused:
        ag.set_paused(paused)
    ag.eseva.fail_rate = st.slider("Simulated e-Seva timeout rate", 0.0, 1.0, 0.0, 0.1)
    use_llm = st.toggle("LLM second reader", value=bool(os.getenv("ANTHROPIC_API_KEY")),
                        help="Needs ANTHROPIC_API_KEY. Without it, the rule-based reader works alone and every "
                             "fact not in the registry needs your confirmation.")
    if st.button("Reset demo data", use_container_width=True):
        ag.eseva.reset()
        st.session_state.clear()
        st.rerun()
    md('<div class="note">Navgarh and its rules are fictional. Output is guidance, not an official decision.</div>')

scheme = SCHEMES[sid]
key = f"{cid}:{sid}"
st.session_state.setdefault("confirm", {})
confirm = st.session_state["confirm"].setdefault(key, {})
person = REGISTRY.get(cid, {}).get("name", "New applicant")

# ----------------------------------------------------------------- masthead
md(f'<div class="mast"><div><div class="org">Government of Navgarh · e-Seva</div>'
   f'<div class="title">{esc(scheme.name)}</div><div class="sub">{esc(scheme.summary)}</div></div>'
   f'<div class="who"><div class="name">{esc(person)}</div><div class="id">{esc(cid)}</div>'
   f'{"<div style=margin-top:6px>" + pill(("r", "Actions paused")) + "</div>" if ag.paused else ""}</div></div>')

tab_check, tab_apps, tab_audit, tab_rules = st.tabs(["Check & apply", "Applications", "Audit log", "Rulebook"])

# ----------------------------------------------------------------- main tab
with tab_check:
    statement = st.text_area("Situation, in the applicant's own words",
                             value=SAMPLES.get(cid, ("", ""))[1] if SAMPLES.get(cid, ("",))[0] == sid else "",
                             height=90, key=f"stmt:{key}")
    a = ag.assess(cid, sid, statement, confirmations=confirm, use_llm=use_llm)
    d, rep = a.decision, a.report

    # ---- verdict ----
    if d.verdict == Verdict.ELIGIBLE:
        md('<div class="verdict g"><span class="tag">Eligible</span>'
           '<div class="head">The applicant qualifies</div>'
           '<div style="color:var(--muted)">Every applicable rule in the rulebook is met.</div></div>')
    elif d.verdict == Verdict.CANNOT_DECIDE:
        need = "".join(f"<li>{esc(scheme.field(n).label)}</li>" for n in d.missing_facts)
        md('<div class="verdict a"><span class="tag">Cannot decide yet</span>'
           '<div class="head">Accord will not guess. It needs these facts confirmed:</div>'
           f'<ul>{need}</ul></div>')
    else:
        items = "".join(f'<li><span class="chip">{esc(r.clause)}</span>{esc(r.explanation)}</li>' for r in d.failed)
        md('<div class="verdict r"><span class="tag">Not eligible</span>'
           f'<div class="head">The applicant does not qualify yet</div><ul>{items}</ul></div>')

    # ---- minimal flip / blockers ----
    if d.verdict == Verdict.NOT_ELIGIBLE:
        if rep.possible and rep.flips:
            best = rep.flips[0]
            n = len(best.changes)
            md(f'<div class="lbl">Smallest change that turns this into a yes · {n} step{"s" if n > 1 else ""}</div>')
            steps = ""
            for i, c in enumerate(best.changes, 1):
                clauses = "".join(f'<span class="chip">{esc(x)}</span>' for x in c.clauses)
                steps += (f'<div class="step"><div class="num">{i}</div><div class="body">{esc(c.sentence(scheme))}'
                          f'<div class="meta">Resolves {clauses} {pill(EFFORT[int(c.effort)])}</div></div></div>')
            md(f'<div class="steps">{steps}</div>')
            if best.still_missing:
                md('<div class="note">After these changes, still to confirm: ' +
                   esc(", ".join(scheme.field(m).label for m in best.still_missing)) + '</div>')
            if len(rep.flips) > 1:
                with st.expander(f"{len(rep.flips) - 1} other option(s) of the same size"):
                    for fl in rep.flips[1:]:
                        st.write(" + ".join(c.sentence(scheme) for c in fl.changes))
        elif rep.blockers:
            md('<div class="lbl">No change the applicant can make would fix this</div>')
            rows = "".join(f'<tr><td><span class="chip">{esc(b.rule.clause)}</span></td>'
                           f'<td>{esc(b.rule.explanation)}</td><td class="muted">{esc(b.why_fixed)}</td></tr>'
                           for b in rep.blockers)
            md(f'<table class="t"><tr><th>Clause</th><th>Reason</th><th>Why it can\'t change</th></tr>{rows}</table>')
        if d.missing_facts:
            md('<div class="note">Also not confirmed yet: ' +
               esc(", ".join(scheme.field(m).label for m in d.missing_facts)) + '</div>')

    # ---- facts ----
    md('<div class="lbl">Facts and where they came from</div>')
    rows = ""
    for f in scheme.fields:
        fa = a.facts[f.name]
        val = fmt_value(fa.value, f) if fa.value is not None else "—"
        srcs = ", ".join(f"{k}: {fmt_value(v, f)}" for k, v in fa.sources.items()) or "—"
        rows += (f'<tr><td>{esc(f.label)}</td><td><b>{esc(val)}</b></td><td>{pill(STATUS_PILL[fa.status])}</td>'
                 f'<td class="muted">{esc(srcs)}</td><td class="muted">{esc(fa.note)}</td></tr>')
    md(f'<table class="t"><tr><th>Fact</th><th>Value</th><th>Status</th><th>Sources</th><th>Note</th></tr>{rows}</table>')

    ask = [f for f in scheme.fields
           if a.facts[f.name].status in (Status.STATED, Status.NEEDS_CONFIRMATION, Status.MISSING, Status.CONFLICT)]
    if ask:
        with st.expander(f"Confirm or fill in {len(ask)} fact(s)", expanded=d.verdict == Verdict.CANNOT_DECIDE):
            with st.form(f"confirm:{key}", border=False):
                new = {}
                cols = st.columns(2)
                for i, f in enumerate(ask):
                    cur = a.facts[f.name]
                    with cols[i % 2]:
                        if f.kind == Kind.BOOL:
                            opts = ["—", "Yes", "No"]
                            pre = {True: "Yes", False: "No"}.get(confirm.get(f.name, cur.value), "—")
                            v = st.selectbox(f.question, opts, index=opts.index(pre), key=f"c:{key}:{f.name}")
                            if v != "—":
                                new[f.name] = (v == "Yes")
                        elif f.kind == Kind.ENUM:
                            opts = ["—", *f.domain]
                            pre = confirm.get(f.name, cur.value)
                            v = st.selectbox(f.question, opts, index=opts.index(pre) if pre in opts else 0,
                                             key=f"c:{key}:{f.name}")
                            if v != "—":
                                new[f.name] = v
                        else:
                            pre = confirm.get(f.name, cur.value)
                            v = st.text_input(f.question, value="" if pre is None else str(pre),
                                              key=f"c:{key}:{f.name}")
                            if v.strip():
                                try:
                                    new[f.name] = int(float(v.replace(",", ""))) if f.kind == Kind.INT else float(v)
                                except ValueError:
                                    st.error(f"'{v}' is not a number")
                if st.form_submit_button("Confirm facts", type="primary"):
                    st.session_state["confirm"][key] = new
                    st.rerun()

    # ---- trace ----
    with st.expander("Why? Rule-by-rule trace"):
        tr = "".join(f'<div class="tr">{pill(OUTCOME_PILL[r.outcome])}<span class="chip">{esc(r.clause)}</span>'
                     f'<div class="rt">{esc(r.text)}<br><small>{esc(r.explanation)}</small></div></div>'
                     for r in d.results)
        md(tr)
        md(f'<div class="note">Decided by deterministic rules, with no LLM involved. The minimal-flip search evaluated '
           f'{rep.searched} candidate profiles. {esc(scheme.disclaimer)}</div>')

    # ---- act ----
    md('<div class="lbl">File the application on e-Seva</div>')
    gates = ""
    for g in a.gates:
        if g.name.startswith("G5"):
            continue
        gid, _, gname = g.name.partition(" ")
        cls = "g" if g.passed else "r"
        gates += (f'<div class="gate {cls}"><span class="gid">{esc(gid)}</span><span class="gname">{esc(gname.capitalize())}</span>'
                  f'<span class="gdet">{esc(g.detail)}</span><span class="gstate">{"PASS" if g.passed else "BLOCKED"}</span></div>')
    md(gates)
    approved = st.checkbox("I approve Accord filing this application on my behalf. I can withdraw it until it is processed.",
                           key=f"ok:{key}", disabled=not a.can_submit)
    if st.button("File application", type="primary", disabled=not (a.can_submit and approved)):
        r = ag.submit(a, approved=approved)
        (st.success if r["ok"] else st.error)(r["message"])
    if not a.can_submit:
        md('<div class="note">Filing stays locked until every gate passes. Accord advises on anything, '
           'but it only acts on verified facts.</div>')

# ----------------------------------------------------------------- applications
with tab_apps:
    c1, c2 = st.columns([1, 2])
    if c1.button("Run end-of-day processing", help="The e-Seva officer decides on all submitted applications."):
        done = ag.eseva.process_pending()
        ag.audit.log("eseva_processed", actor="eseva", apps=[(x.app_id, x.status) for x in done])
        st.success(f"Processed {len(done)} application(s).")
    c2.markdown('<div class="note">After processing, an application can no longer be withdrawn (RULEBOOK ES-2).</div>',
                unsafe_allow_html=True)
    apps = ag.eseva.list()
    if not apps:
        md('<div class="note">No applications yet.</div>')
    else:
        hdr = st.columns([2.2, 2.2, 1.4, 3.6, 1])
        for col, h in zip(hdr, ["Application", "Applicant", "Status", "Officer note / filed", ""]):
            col.markdown(f'<div class="lbl" style="margin:4px 0">{h}</div>', unsafe_allow_html=True)
        for app in apps:
            cols = st.columns([2.2, 2.2, 1.4, 3.6, 1])
            cols[0].markdown(f'<span class="chip">{esc(app.app_id)}</span>', unsafe_allow_html=True)
            cols[1].write(f"{REGISTRY.get(app.citizen_id, {}).get('name', app.citizen_id)}")
            cols[2].markdown(pill(APP_PILL[app.status]), unsafe_allow_html=True)
            cols[3].caption(app.officer_note or datetime.fromtimestamp(app.created_at).strftime("Filed %d %b, %H:%M:%S"))
            if app.status == "submitted" and cols[4].button("Undo", key=f"w:{app.app_id}"):
                r = ag.withdraw(app.app_id)
                (st.success if r["ok"] else st.error)(r["message"])
                st.rerun()

# ----------------------------------------------------------------- audit
with tab_audit:
    show_all = st.checkbox("Include every assessment", key="show_assess")
    rows = [{"Time": datetime.fromtimestamp(r["ts"]).strftime("%H:%M:%S"), "Actor": r["actor"], "Event": r["event"],
             "Citizen": r["citizen_id"], "Detail": r["detail"]} for r in ag.audit.rows(300)
            if r["event"] != "assess" or show_all]
    md('<div class="note" style="margin-bottom:8px">Every assessment, gate decision, action, timeout and undo, '
       'with who did it.</div>')
    st.dataframe(rows, use_container_width=True, hide_index=True)

with tab_rules:
    with open(os.path.join(ROOT, "RULEBOOK.md")) as fh:
        st.markdown(fh.read())
