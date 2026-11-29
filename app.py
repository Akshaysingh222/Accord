"""Accord: a benefits agent that explains the "no".   Run:  streamlit run app.py"""
from __future__ import annotations

import html
import os
from datetime import datetime

import streamlit as st

from accord.agent import Accord, Actor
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
st.markdown("""<style>
.banner{border:1px solid var(--line);border-left:4px solid var(--c);background:var(--cbg);border-radius:6px;
  padding:10px 14px;margin:8px 0;color:var(--text);font-size:.9rem;}
.sms{font-family:ui-monospace,Menlo,monospace;border:1px dashed var(--line);border-radius:6px;padding:8px 12px;
  color:var(--muted);font-size:.82rem;margin:6px 0;}
.sms b{color:var(--text);letter-spacing:.2em;}
</style>""", unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape(str(x))


def md(s: str):
    st.markdown(s, unsafe_allow_html=True)


APP_VERSION = "3"   # bump when Accord/ESeva change, so a stale cached agent from old code is never reused


@st.cache_resource
def get_agent(version: str) -> Accord:
    return Accord(ESeva(os.path.join(DATA, "eseva.db")), os.path.join(DATA, "accord.db"))


ag = get_agent(APP_VERSION)
OPERATOR_PIN = os.getenv("OPERATOR_PIN", "navgarh")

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
    "NV-9999": ("nssc", "I'm 25, I earn 12k a month, I have 100 days of registered work and my own bank account. "
                        "I live in Navgarh. Not a government employee."),
}
STATUS_PILL = {
    Status.VERIFIED: ("g", "Verified · registry"), Status.CONFIRMED: ("g", "Confirmed by applicant"),
    Status.STATED: ("a", "Stated · unverified"), Status.NEEDS_CONFIRMATION: ("a", "Unclear · confirm"),
    Status.CONFLICT: ("r", "Conflicts with registry"), Status.SELF_CONFLICT: ("r", "Contradicts message"),
    Status.MISSING: ("n", "Missing"),
}
OUTCOME_PILL = {Outcome.PASS: ("g", "PASS"), Outcome.FAIL: ("r", "FAIL"),
                Outcome.UNKNOWN: ("a", "UNKNOWN"), Outcome.NOT_APPLICABLE: ("n", "N/A")}
EFFORT = {1: ("g", "Low effort"), 2: ("a", "Medium effort"), 3: ("r", "High effort")}
APP_PILL = {"submitted": ("b", "Submitted"), "withdrawn": ("n", "Withdrawn"),
            "approved": ("g", "Approved"), "rejected": ("r", "Rejected")}


def pill(cls_label) -> str:
    cls, label = cls_label
    return f'<span class="pill {cls}">{esc(label)}</span>'


def banner(cls: str, text: str):
    md(f'<div class="banner {cls}">{text}</div>')


def flash():
    for kind, msg in st.session_state.pop("flash", []):
        banner({"ok": "g", "err": "r", "info": "b"}[kind], esc(msg))


def push_flash(kind: str, msg: str):
    st.session_state.setdefault("flash", []).append((kind, msg))


ss = st.session_state
ss.setdefault("confirm", {})
ss.setdefault("corrections", {})
ss.setdefault("verified", {})          # citizen_id -> True once OTP passed in this browser session
ss.setdefault("sms", {})
ss.setdefault("operator", None)
ss.setdefault("ok_n", 0)              # bump to reset the approval tick after filing

# ----------------------------------------------------------------- sidebar
with st.sidebar:
    md('<div class="brand">ACC<span>O</span>RD</div>'
       '<div class="brandsub">Benefits agent for Navgarh e-Seva</div>')
    view = st.radio("View", ["Applicant", "e-Seva operator"], horizontal=True, label_visibility="collapsed")
    people = {cid: f"{cid}  ·  {rec['name']}" for cid, rec in REGISTRY.items()}
    people["NV-9999"] = "NV-9999  ·  New applicant (no record)"
    cid = st.selectbox("Applicant", list(people), format_func=people.get)
    default_scheme = SAMPLES.get(cid, ("nvs", ""))[0]
    sid = st.selectbox("Scheme", list(SCHEMES), index=list(SCHEMES).index(default_scheme),
                       format_func=lambda s: SCHEMES[s].name)

    llm_available = bool(os.getenv("ANTHROPIC_API_KEY"))
    if llm_available:
        use_llm = st.toggle("LLM second reader", value=True)
    else:
        use_llm = False
        st.toggle("LLM second reader: unavailable", value=False, disabled=True,
                  help="No API key is configured on this deployment, so only the rule-based reader runs. "
                       "Accord says so on screen instead of pretending a second reader checked your message.")

    if view == "e-Seva operator":
        st.divider()
        if not ss["operator"]:
            md('<div class="lbl" style="margin-top:0">Operator sign-in</div>')
            name = st.text_input("Operator name", value="demo-operator")
            pin = st.text_input("Operator PIN", type="password", help="Demo PIN: navgarh")
            if st.button("Sign in", use_container_width=True):
                if pin == OPERATOR_PIN and name.strip():
                    ss["operator"] = name.strip()
                    ag.audit.log("operator_sign_in", actor=f"operator:{name.strip()}")
                    st.rerun()
                else:
                    st.error("Wrong PIN.")
        else:
            op = Actor("operator", ss["operator"])
            md(f'<div class="lbl" style="margin-top:0">Signed in as {esc(ss["operator"])}</div>')
            paused = st.toggle("Pause all actions", value=ag.paused, help="Kill switch. Blocks every filing immediately.")
            if paused != ag.paused:
                ag.set_paused(paused, actor=op)
                st.rerun()
            ss["fail_rate_v"] = st.slider("Simulated e-Seva timeout rate", 0.0, 1.0,
                                          float(ss.get("fail_rate_v", 0.0)), 0.1)
            c1, c2 = st.columns(2)
            if c1.button("Reset demo", use_container_width=True):
                ag.eseva.reset()
                ag.audit.clear()
                op_name = ss["operator"]
                ss.clear()
                ss["operator"] = op_name
                st.rerun()
            if c2.button("Sign out", use_container_width=True):
                ss["operator"] = None
                st.rerun()
    ag.eseva.fail_rate = float(ss.get("fail_rate_v", 0.0))
    md('<div class="note">Navgarh and its rules are fictional. Output is guidance, not an official decision.</div>')

scheme = SCHEMES[sid]
key = f"{cid}:{sid}"
confirm = ss["confirm"].setdefault(key, {})
corrections = ss["corrections"].setdefault(key, set())
person = REGISTRY.get(cid, {}).get("name", "New applicant")
operator_actor = Actor("operator", ss["operator"]) if (view == "e-Seva operator" and ss["operator"]) else None
applicant_actor = Actor("citizen", cid, cid if ss["verified"].get(cid) else None)
actor = operator_actor or applicant_actor

# ----------------------------------------------------------------- masthead
id_pill = pill(("g", "Identity verified")) if ss["verified"].get(cid) else pill(("n", "Not verified"))
md(f'<div class="mast"><div><div class="org">Government of Navgarh · e-Seva</div>'
   f'<div class="title">{esc(scheme.name)}</div><div class="sub">{esc(scheme.summary)}</div></div>'
   f'<div class="who"><div class="name">{esc(person)}</div><div class="id">{esc(cid)}</div>'
   f'<div style="margin-top:6px">{id_pill}{" " + pill(("r", "Actions paused")) if ag.paused else ""}</div></div></div>')
flash()

tabs = ["Check & apply", "Applications", "Audit log", "Rulebook"]
if operator_actor:
    tabs.insert(2, "Operator queue")
T = dict(zip(tabs, st.tabs(tabs)))

# ----------------------------------------------------------------- main tab
with T["Check & apply"]:
    statement = st.text_area("Situation, in the applicant's own words",
                             value=SAMPLES.get(cid, ("", ""))[1] if SAMPLES.get(cid, ("",))[0] == sid else "",
                             height=90, key=f"stmt:{key}")
    stmt_v = abs(hash(statement)) % 10**8      # new message -> fresh confirmation widgets (no stale pre-fill)
    a = ag.assess(cid, sid, statement, confirmations=confirm, corrections=corrections, use_llm=use_llm,
                  actor=applicant_actor, log=False)
    d, rep = a.decision, a.report

    # ---- reading problems: never silent ----
    for p in a.read.problems(statement):
        banner("a", esc(p))
    if a.read.reading.ambiguous:
        banner("a", "Some parts of the message were unclear, so Accord didn't guess: " +
               "; ".join(f"<b>{esc(scheme.field(k).label)}</b>: {esc(v)}" for k, v in a.read.reading.ambiguous.items()
                         if k in {f.name for f in scheme.fields}))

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
    readers = "rule-based reader + LLM reader" if a.read.llm_used else "rule-based reader only (LLM unavailable)"
    md(f'<div class="lbl">Facts and where they came from <span style="text-transform:none;letter-spacing:0;'
       f'font-weight:400">· {esc(readers)}</span></div>')
    rows = ""
    for f in scheme.fields:
        fa = a.facts[f.name]
        val = fmt_value(fa.value, f) if fa.value is not None else "—"
        srcs = ", ".join(f"{k}: {fmt_value(v, f)}" for k, v in fa.sources.items()) or "—"
        rows += (f'<tr><td>{esc(f.label)}</td><td><b>{esc(val)}</b></td><td>{pill(STATUS_PILL[fa.status])}</td>'
                 f'<td class="muted">{esc(srcs)}</td><td class="muted">{esc(fa.note)}</td></tr>')
    md(f'<table class="t"><tr><th>Fact</th><th>Value</th><th>Status</th><th>Sources</th><th>Note</th></tr>{rows}</table>')

    ask = [f for f in scheme.fields if a.facts[f.name].status in
           (Status.STATED, Status.NEEDS_CONFIRMATION, Status.MISSING, Status.CONFLICT, Status.SELF_CONFLICT)]
    if ask:
        open_it = d.verdict == Verdict.CANNOT_DECIDE or any(a.facts[f.name].status == Status.SELF_CONFLICT for f in ask)
        with st.expander(f"Confirm or correct {len(ask)} fact(s)", expanded=open_it):
            md('<div class="note" style="margin-top:0">Pre-filled from your message. Each confirmation is kept: '
               'confirming one fact never resets the others. Leave a field blank to skip it.</div>')
            with st.form(f"confirm:{key}:{stmt_v}", border=False):
                new = {}
                cols = st.columns(2)
                for i, f in enumerate(ask):
                    cur = a.facts[f.name]
                    stated = next((v for k, v in cur.sources.items() if k in ("regex", "llm")), None)
                    pre = confirm.get(f.name, stated if stated is not None else cur.value)
                    wkey = f"c:{key}:{stmt_v}:{f.name}"
                    with cols[i % 2]:
                        if f.kind == Kind.BOOL:
                            opts = ["—", "Yes", "No"]
                            v = st.selectbox(f.question, opts, index=opts.index({True: "Yes", False: "No"}.get(pre, "—")),
                                             key=wkey)
                            if v != "—":
                                new[f.name] = (v == "Yes")
                        elif f.kind == Kind.ENUM:
                            opts = ["—", *f.domain]
                            v = st.selectbox(f.question, opts, index=opts.index(pre) if pre in opts else 0, key=wkey)
                            if v != "—":
                                new[f.name] = v
                        else:
                            v = st.text_input(f.question, value="" if pre is None else str(pre), key=wkey)
                            if v.strip():
                                try:
                                    new[f.name] = int(float(v.replace(",", ""))) if f.kind == Kind.INT else float(v)
                                except ValueError:
                                    st.error(f"'{v}' is not a number")
                correcting = st.checkbox("I'm correcting what I wrote in my message (use these values instead)",
                                         key=f"corr:{key}:{stmt_v}")
                if st.form_submit_button("Confirm facts", type="primary"):
                    merged = {**confirm, **new}                       # merge, never replace
                    ss["confirm"][key] = merged
                    if correcting:
                        ss["corrections"][key] = set(corrections) | set(new)
                    ag.audit.log("facts_confirmed", cid, actor=actor.label, scheme=sid, facts=new,
                                 correcting=correcting)
                    st.rerun()
            if confirm and st.button("Clear my confirmations", key=f"clr:{key}"):
                ss["confirm"][key] = {}
                ss["corrections"][key] = set()
                st.rerun()

    if a.conflicts or not a.read.reading.understood_anything and statement.strip():
        if st.button("Ask an e-Seva operator to review this", key=f"help:{key}"):
            reason = "record_correction" if a.conflicts else "could_not_read_message"
            detail = ("Conflicts on: " + ", ".join(scheme.field(n).label for n in a.conflicts)) if a.conflicts \
                else f"Message not understood: {statement[:200]}"
            esc_id = ag.request_help(cid, sid, reason, detail, actor)
            push_flash("info", f"Ticket #{esc_id} placed in the e-Seva operator queue.")
            st.rerun()

    # ---- trace ----
    with st.expander("Why? Rule-by-rule trace"):
        tr = "".join(f'<div class="tr">{pill(OUTCOME_PILL[r.outcome])}<span class="chip">{esc(r.clause)}</span>'
                     f'<div class="rt">{esc(r.text)}<br><small>{esc(r.explanation)}</small></div></div>'
                     for r in d.results)
        md(tr)
        md(f'<div class="note">Decided by deterministic rules, with no LLM involved. The minimal-flip search evaluated '
           f'{rep.searched} candidate profiles. {esc(scheme.disclaimer)}</div>')

    # ---- identity ----
    md('<div class="lbl">File the application on e-Seva</div>')
    if not ss["verified"].get(cid):
        target = cid if ag.eseva.mobile_for(cid) else None
        with st.container(border=True):
            if target:
                mob = ag.eseva.mobile_for(cid)
                md(f'<div style="font-size:.9rem">Verify the applicant with a one-time code sent to the mobile on record '
                   f'(+91 ••••••{esc(mob[-4:])}).</div>')
            else:
                md('<div style="font-size:.9rem">New applicant: enter a mobile number to receive a one-time code.</div>')
                target = st.text_input("Mobile number", key=f"mob:{cid}", max_chars=10)
            c1, c2 = st.columns([1, 2])
            if c1.button("Send code", key=f"otp:{cid}", disabled=not target):
                ss["sms"][cid] = (target, ag.eseva.send_otp(target))
                ag.audit.log("otp_sent", cid, actor="e-seva", to=f"••••{str(target)[-4:]}")
            if cid in ss["sms"]:
                t_, code = ss["sms"][cid]
                md(f'<div class="sms">Simulated SMS to ••••{esc(str(t_)[-4:])}: your e-Seva code is <b>{esc(code)}</b></div>')
                entered = c2.text_input("Enter code", key=f"code:{cid}", max_chars=6, label_visibility="collapsed",
                                        placeholder="6-digit code")
                if st.button("Verify", key=f"ver:{cid}"):
                    ok, msg = ag.eseva.verify_otp(t_, entered)
                    ag.audit.log("otp_verified" if ok else "otp_failed", cid, actor=f"citizen:{cid}", msg=msg)
                    if ok:
                        ss["verified"][cid] = True
                        ss["sms"].pop(cid, None)
                        push_flash("ok", "Identity verified.")
                        st.rerun()
                    else:
                        st.error(msg)

    # ---- gates (always live: recomputed after every action) ----
    ok_key = f"ok:{key}:{ss['ok_n']}"
    approved_now = bool(ss.get(ok_key))
    gates = ag._gates(cid, sid, a.facts, a.report, approved_now, applicant_actor)
    html_g = ""
    for g in gates:
        gid, _, gname = g.name.partition(" ")
        waiting = gid == "G5" and not g.passed
        cls = "g" if g.passed else ("a" if waiting else "r")
        state = "PASS" if g.passed else ("WAITING" if waiting else "BLOCKED")
        html_g += (f'<div class="gate {cls}"><span class="gid">{esc(gid)}</span><span class="gname">{esc(gname.capitalize())}</span>'
                   f'<span class="gdet">{esc(g.detail)}</span><span class="gstate">{state}</span></div>')
    md(html_g)
    others_ok = all(g.passed for g in gates if not g.name.startswith("G5"))
    st.checkbox("I approve Accord filing this application on my behalf. I can withdraw it until it is processed.",
                key=ok_key, disabled=not others_ok)
    if st.button("File application", type="primary", disabled=not (others_ok and approved_now)):
        a_live = ag.assess(cid, sid, statement, confirmations=confirm, corrections=corrections, use_llm=use_llm,
                           actor=applicant_actor)
        r = ag.submit(a_live, approved=True, actor=applicant_actor)
        push_flash("ok" if r["ok"] else "err", r["message"])
        ss["ok_n"] += 1
        st.rerun()
    if not others_ok:
        md('<div class="note">Filing stays locked until every gate passes. Accord advises on anything, '
           'but it only acts on verified facts, for a verified applicant.</div>')

# ----------------------------------------------------------------- applications
with T["Applications"]:
    c1, c2 = st.columns([1, 2])
    if operator_actor:
        if c1.button("Run end-of-day processing", help="The e-Seva officer decides on all submitted applications."):
            done = ag.eseva.process_pending()
            ag.audit.log("eseva_processed", actor=operator_actor.label, apps=[(x.app_id, x.status) for x in done])
            push_flash("ok", f"Processed {len(done)} application(s).")
            st.rerun()
    c2.markdown('<div class="note">After processing, an application can no longer be withdrawn (RULEBOOK ES-2). '
                'Only the verified applicant or an operator can withdraw.</div>', unsafe_allow_html=True)
    apps = ag.eseva.list() if operator_actor else ag.eseva.list(cid)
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
                who = operator_actor or Actor("citizen", app.citizen_id,
                                              app.citizen_id if ss["verified"].get(app.citizen_id) else None)
                r = ag.withdraw(app.app_id, actor=who)
                push_flash("ok" if r["ok"] else "err", r["message"])
                st.rerun()

# ----------------------------------------------------------------- operator queue
if operator_actor:
    with T["Operator queue"]:
        md('<div class="note" style="margin-top:0">Where "ask a human" goes: portal failures, record-correction '
           'requests and messages Accord could not read.</div>')
        items = ag.eseva.escalations()
        if not items:
            md('<div class="note">Queue is empty.</div>')
        for e in items:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                c1.markdown(f'<span class="chip">#{e["id"]}</span>{pill(("a", "Open") if e["status"] == "open" else ("g", "Resolved"))} '
                            f'<b>{esc(e["reason"].replace("_", " ").capitalize())}</b> · '
                            f'{esc(REGISTRY.get(e["citizen_id"], {}).get("name", e["citizen_id"]))} · {esc(e["scheme_id"].upper())}'
                            f'<div class="note" style="margin-top:4px">{esc(e["detail"])}</div>'
                            + (f'<div class="note">Resolved by {esc(e["resolved_by"])}: {esc(e["resolution"])}</div>'
                               if e["status"] == "resolved" else ""), unsafe_allow_html=True)
                if e["status"] == "open":
                    note = c1.text_input("Resolution note", key=f"res:{e['id']}", label_visibility="collapsed",
                                         placeholder="What did you do? (e.g. called applicant, corrected record)")
                    if c2.button("Resolve", key=f"rb:{e['id']}", disabled=not note.strip()):
                        ag.resolve(e["id"], note.strip(), operator_actor)
                        st.rerun()

# ----------------------------------------------------------------- audit
with T["Audit log"]:
    show_all = st.checkbox("Include every assessment", key="show_assess")
    rows = [{"Time": datetime.fromtimestamp(r["ts"]).strftime("%H:%M:%S"), "Actor": r["actor"], "Event": r["event"],
             "Applicant": r["citizen_id"], "Detail": r["detail"]} for r in ag.audit.rows(300)
            if (r["event"] != "assess" or show_all) and (operator_actor or r["citizen_id"] in ("", cid))]
    md('<div class="note" style="margin-bottom:8px">Every confirmation, gate decision, action, timeout, escalation and '
       'undo, with who did it. Applicants see their own entries; operators see everything.</div>')
    st.dataframe(rows, use_container_width=True, hide_index=True)

with T["Rulebook"]:
    with open(os.path.join(ROOT, "RULEBOOK.md")) as fh:
        st.markdown(fh.read())
