"""Accord: a benefits agent that explains the "no".   Run:  streamlit run app.py"""
from __future__ import annotations

import html
import json
import os
import uuid
from datetime import datetime

import streamlit as st

from accord.agent import OPERATORS, Accord, Actor
from accord.engine import Verdict
from accord.eseva import REGISTRY, ESeva, valid_mobile
from accord.extract import Status, message_id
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
/* section navigation styled as tabs (a radio, so the selected section survives every rerun) */
.st-key-nav [role="radiogroup"]{gap:0 !important;border-bottom:1px solid var(--line);margin-bottom:14px;flex-wrap:wrap;}
.st-key-nav label{padding:8px 16px 10px !important;margin:0 !important;border-bottom:2px solid transparent;cursor:pointer;}
.st-key-nav label:has(input:checked){border-bottom-color:var(--green);}
.st-key-nav label:has(input:checked) p{color:var(--green) !important;}
.st-key-nav label > div:first-child{display:none !important;}
</style>""", unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape(str(x))


def md(s: str):
    st.markdown(s, unsafe_allow_html=True)


APP_VERSION = "4"   # bump when Accord/ESeva change, so a stale cached agent from old code is never reused
ss = st.session_state
ss.setdefault("sandbox", uuid.uuid4().hex[:10])


@st.cache_resource(max_entries=300)
def get_agent(version: str, sandbox: str) -> Accord:
    """Each visitor gets their own sandboxed Navgarh: one judge's filings, pauses or lockouts never affect another."""
    d = os.path.join(DATA, sandbox)
    os.makedirs(d, exist_ok=True)
    return Accord(ESeva(os.path.join(d, "eseva.db")), os.path.join(d, "accord.db"))


ag = get_agent(APP_VERSION, ss["sandbox"])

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
# Technical labels for operators; plain words for applicants.
STATUS_OP = {
    Status.VERIFIED: ("g", "Verified · registry"), Status.CONFIRMED: ("g", "Confirmed by applicant"),
    Status.STATED: ("a", "Stated · unverified"), Status.NEEDS_CONFIRMATION: ("a", "Unclear · confirm"),
    Status.CONFLICT: ("r", "Conflicts with registry"), Status.SELF_CONFLICT: ("r", "Contradicts message"),
    Status.MISSING: ("n", "Missing"),
}
STATUS_PLAIN = {
    Status.VERIFIED: ("g", "Government record"), Status.CONFIRMED: ("g", "You confirmed"),
    Status.STATED: ("a", "From your message · please confirm"), Status.NEEDS_CONFIRMATION: ("a", "Unclear · please confirm"),
    Status.CONFLICT: ("r", "Doesn't match government record"), Status.SELF_CONFLICT: ("r", "Doesn't match what you wrote"),
    Status.MISSING: ("n", "Not provided"),
}
SOURCE_PLAIN = {"regex": "your message", "llm": "your message (AI reader)", "registry": "government record",
                "person": "you confirmed", "operator": "e-Seva operator"}
GATE_PLAIN = {"G0": "Your identity is checked", "G1": "The service is running", "G2": "You qualify",
              "G3": "Your details are confirmed", "G4": "Nothing contradicts", "G5": "You approve filing",
              "G6": "Not already applied"}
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
    for kind, msg in ss.pop("flash", []):
        banner({"ok": "g", "err": "r", "info": "b"}[kind], esc(msg))


def push_flash(kind: str, msg: str):
    ss.setdefault("flash", []).append((kind, msg))


for k, v in (("confirm", {}), ("corrections", {}), ("verified", {}), ("sms", {}), ("operator", None), ("ok_n", 0)):
    ss.setdefault(k, v)

# ----------------------------------------------------------------- sidebar: role + operator tools only
with st.sidebar:
    md('<div class="brand">ACC<span>O</span>RD</div>'
       '<div class="brandsub">Benefits agent for Navgarh e-Seva</div>')
    view = st.radio("View", ["Applicant", "e-Seva operator"], horizontal=True, label_visibility="collapsed")
    is_op_view = view == "e-Seva operator"

    llm_available = bool(os.getenv("ANTHROPIC_API_KEY"))
    if llm_available:
        use_llm = st.toggle("LLM second reader", value=True)
    else:
        use_llm = False
        st.toggle("LLM second reader: unavailable", value=False, disabled=True,
                  help="No API key is configured on this deployment, so only the rule-based reader runs. "
                       "Accord says so on screen instead of pretending a second reader checked your message.")

    if is_op_view:
        st.divider()
        if not ss["operator"]:
            md('<div class="lbl" style="margin-top:0">Operator sign-in</div>')
            with st.form("op_signin", border=False):
                op_id = st.selectbox("Operator", list(OPERATORS), format_func=lambda o: OPERATORS[o]["name"])
                pin = st.text_input("PIN", type="password", help="Demo PIN: navgarh. 3 wrong PINs lock the account.")
                if st.form_submit_button("Sign in", use_container_width=True):
                    who, msg = ag.operator_sign_in(op_id, pin)
                    if who:
                        ss["operator"] = op_id
                        st.rerun()
                    st.error(msg)
        else:
            op = Actor("operator", ss["operator"])
            md(f'<div class="lbl" style="margin-top:0">Signed in</div><div class="note" style="margin-top:0">'
               f'{esc(OPERATORS[ss["operator"]]["name"])}</div>')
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
                keep = {k: ss[k] for k in ("operator", "sandbox")}
                ss.clear()
                ss.update(keep)
                st.rerun()
            if c2.button("Sign out", use_container_width=True):
                ss["operator"] = None
                st.rerun()
    ag.eseva.fail_rate = float(ss.get("fail_rate_v", 0.0))
    md('<div class="note">Navgarh and its rules are fictional. Output is guidance, not an official decision. '
       'Your session has its own private copy of the demo data.</div>')

operator_actor = Actor("operator", ss["operator"]) if (is_op_view and ss["operator"]) else None
plain = operator_actor is None           # applicants see plain language; operators see the technical view
STATUS_PILL = STATUS_PLAIN if plain else STATUS_OP

# ----------------------------------------------------------------- applicant + scheme pickers (in the page, not hidden in the sidebar)
people = {cid: f"{cid}  ·  {rec['name']}" for cid, rec in REGISTRY.items()}
people["NV-9999"] = "NV-9999  ·  New applicant (no record)"
pc1, pc2 = st.columns([1, 1])
cid = pc1.selectbox("Applicant", list(people), format_func=people.get)
default_scheme = SAMPLES.get(cid, ("nvs", ""))[0]
sid = pc2.selectbox("Scheme", list(SCHEMES), index=list(SCHEMES).index(default_scheme),
                    format_func=lambda s: SCHEMES[s].name)

scheme = SCHEMES[sid]
key = f"{cid}:{sid}"
confirm = ss["confirm"].setdefault(key, {})
corrections = ss["corrections"].setdefault(key, {})
person = (ag.eseva.registry.get(cid) or {}).get("name", "New applicant")
vinfo = ss["verified"].get(cid)          # None | "registered" | "entered"
applicant_actor = Actor("citizen", cid, cid if vinfo else None, vinfo or "registered")
actor = operator_actor or applicant_actor

# ----------------------------------------------------------------- masthead
id_pill = pill(("g", "Identity verified")) if vinfo else pill(("n", "Not verified"))
md(f'<div class="mast"><div><div class="org">Government of Navgarh · e-Seva</div>'
   f'<div class="title">{esc(scheme.name)}</div><div class="sub">{esc(scheme.summary)}</div></div>'
   f'<div class="who"><div class="name">{esc(person)}</div><div class="id">{esc(cid)}</div>'
   f'<div style="margin-top:6px">{id_pill}{" " + pill(("r", "Actions paused")) if ag.paused else ""}</div></div></div>')
flash()

pages = ["Check & apply", "Applications", "Audit log", "Rulebook"]
if operator_actor:
    n_open = len(ag.eseva.escalations("open"))
    pages.insert(2, f"Operator queue ({n_open})")
page = st.radio("Section", pages, horizontal=True, label_visibility="collapsed", key="nav")   # stays put on reruns

# ----------------------------------------------------------------- check & apply
if page == "Check & apply":
    statement = st.text_area("Your situation, in your own words" if plain else "Situation, in the applicant's own words",
                             value=SAMPLES.get(cid, ("", ""))[1] if SAMPLES.get(cid, ("",))[0] == sid else "",
                             height=90, key=f"stmt:{key}")
    msg_id = message_id(statement)
    a = ag.assess(cid, sid, statement, confirmations=confirm, corrections=corrections, use_llm=use_llm,
                  actor=applicant_actor, log=False)
    d, rep = a.decision, a.report

    for p in a.read.problems(statement):
        banner("a", esc(p))
    amb = {k: v for k, v in a.read.reading.ambiguous.items() if k in {f.name for f in scheme.fields}}
    if amb:
        banner("a", "Some parts of the message were unclear, so Accord didn't guess: " +
               "; ".join(f"<b>{esc(scheme.field(k).label)}</b>: {esc(v)}" for k, v in amb.items()))

    # ---- verdict ----
    if d.verdict == Verdict.ELIGIBLE:
        md('<div class="verdict g"><span class="tag">Eligible</span>'
           f'<div class="head">{"You qualify" if plain else "The applicant qualifies"}</div>'
           '<div style="color:var(--muted)">Every rule that applies is met.</div></div>')
    elif d.verdict == Verdict.CANNOT_DECIDE:
        need = "".join(f"<li>{esc(scheme.field(n).label)}</li>" for n in d.missing_facts)
        md('<div class="verdict a"><span class="tag">Cannot decide yet</span>'
           '<div class="head">Accord won\'t guess. Please confirm:</div>'
           f'<ul>{need}</ul></div>')
    else:
        items = "".join(f'<li><span class="chip">{esc(r.clause)}</span>{esc(r.explanation)}</li>' for r in d.failed)
        md('<div class="verdict r"><span class="tag">Not eligible yet</span>'
           f'<div class="head">{"You don" + chr(39) + "t qualify yet. Here is why" if plain else "The applicant does not qualify yet"}</div>'
           f'<ul>{items}</ul></div>')

    if d.verdict == Verdict.NOT_ELIGIBLE:
        if rep.possible and rep.flips:
            best = rep.flips[0]
            n = len(best.changes)
            md(f'<div class="lbl">{"What would change the answer" if plain else "Smallest change that turns this into a yes"}'
               f' · {n} step{"s" if n > 1 else ""}</div>')
            steps = ""
            for i, c in enumerate(best.changes, 1):
                clauses = "".join(f'<span class="chip">{esc(x)}</span>' for x in c.clauses)
                steps += (f'<div class="step"><div class="num">{i}</div><div class="body">{esc(c.sentence(scheme))}'
                          f'<div class="meta">Rule {clauses} {pill(EFFORT[int(c.effort)])}</div></div></div>')
            md(f'<div class="steps">{steps}</div>')
            if best.still_missing:
                md('<div class="note">After these changes, still to confirm: ' +
                   esc(", ".join(scheme.field(m).label for m in best.still_missing)) + '</div>')
            if len(rep.flips) > 1:
                with st.expander(f"{len(rep.flips) - 1} other option(s) of the same size"):
                    for fl in rep.flips[1:]:
                        st.write(" + ".join(c.sentence(scheme) for c in fl.changes))
        elif rep.blockers:
            md('<div class="lbl">No change you can make would fix this</div>' if plain else
               '<div class="lbl">No change the applicant can make would fix this</div>')
            rows = "".join(f'<tr><td><span class="chip">{esc(b.rule.clause)}</span></td>'
                           f'<td>{esc(b.rule.explanation)}</td><td class="muted">{esc(b.why_fixed)}</td></tr>'
                           for b in rep.blockers)
            md(f'<table class="t"><tr><th>Rule</th><th>Reason</th><th>Why it can\'t change</th></tr>{rows}</table>')
        if d.missing_facts:
            md('<div class="note">Also not confirmed yet: ' +
               esc(", ".join(scheme.field(m).label for m in d.missing_facts)) + '</div>')

    # ---- facts ----
    if plain:
        md('<div class="lbl">Your details</div>')
    else:
        readers = "rule-based reader + LLM reader" if a.read.llm_used else "rule-based reader only (LLM unavailable)"
        md(f'<div class="lbl">Facts and where they came from <span style="text-transform:none;letter-spacing:0;'
           f'font-weight:400">· {esc(readers)}</span></div>')
    rows = ""
    for f in scheme.fields:
        fa = a.facts[f.name]
        if plain and fa.status == Status.MISSING and not any(r.field == f.name and r.outcome != Outcome.NOT_APPLICABLE
                                                            for r in d.results):
            continue                     # don't show applicants questions that don't apply to them
        val = fmt_value(fa.value, f) if fa.value is not None else "—"
        if plain:
            srcs = ", ".join(f"{SOURCE_PLAIN.get(k, k)}: {fmt_value(v, f)}" for k, v in fa.sources.items()) or "—"
        else:
            srcs = ", ".join(f"{k}: {fmt_value(v, f)}" for k, v in fa.sources.items()) or "—"
        rows += (f'<tr><td>{esc(f.label)}</td><td><b>{esc(val)}</b></td><td>{pill(STATUS_PILL[fa.status])}</td>'
                 f'<td class="muted">{esc(srcs)}</td><td class="muted">{esc(fa.note)}</td></tr>')
    md(f'<table class="t"><tr><th>Detail</th><th>Value</th><th>Status</th><th>Where it came from</th><th>Note</th></tr>'
       f'{rows}</table>')

    ask = [f for f in scheme.fields if a.facts[f.name].status in
           (Status.STATED, Status.NEEDS_CONFIRMATION, Status.MISSING, Status.CONFLICT, Status.SELF_CONFLICT)
           and any(r.field == f.name and r.outcome != Outcome.NOT_APPLICABLE for r in d.results)
           or f.name in {r.applies_if[0] for r in scheme.rules if r.applies_if} and a.facts[f.name].value is None]
    if ask:
        open_it = d.verdict == Verdict.CANNOT_DECIDE or any(a.facts[f.name].status == Status.SELF_CONFLICT for f in ask)
        with st.expander(f"Confirm or correct {len(ask)} detail(s)", expanded=open_it):
            md('<div class="note" style="margin-top:0">Pre-filled from your current message. Confirmations are kept, '
               'but only for this exact message. If you edit the message, anything it now contradicts or makes '
               'unclear must be confirmed again.</div>')
            with st.form(f"confirm:{key}:{msg_id}", border=False):
                new = {}
                cols = st.columns(2)
                for i, f in enumerate(ask):
                    cur = a.facts[f.name]
                    stated = next((v for k, v in cur.sources.items() if k in ("regex", "llm")), None)
                    prev = confirm.get(f.name)
                    prev_v = prev["value"] if isinstance(prev, dict) else prev
                    pre = stated if stated is not None else (prev_v if prev_v is not None else cur.value)
                    wkey = f"c:{key}:{msg_id}:{f.name}"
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
                correcting = st.checkbox("I'm correcting what I wrote in my message (applies to this message only)",
                                         key=f"corr:{key}:{msg_id}")
                if st.form_submit_button("Confirm", type="primary"):
                    merged = dict(confirm)
                    merged.update({n: {"value": v, "msg": msg_id} for n, v in new.items()})   # merge, never replace
                    ss["confirm"][key] = merged
                    if correcting:
                        ss["corrections"][key] = {**corrections, **{n: msg_id for n in new}}
                    ag.audit.log("facts_confirmed", cid, actor=actor.label, scheme=sid, facts=new,
                                 correcting=correcting, message=msg_id)
                    st.rerun()
            if confirm and st.button("Clear my confirmations", key=f"clr:{key}"):
                ss["confirm"][key] = {}
                ss["corrections"][key] = {}
                st.rerun()

    if a.conflicts or amb or a.read.reading.unread or (statement.strip() and not a.read.reading.understood_anything):
        if st.button("Ask an e-Seva operator to check this", key=f"help:{key}"):
            reason = "record_correction" if any(a.facts[n].status == Status.CONFLICT for n in a.conflicts) else \
                ("contradiction" if a.conflicts else "could_not_read_message")
            esc_id = ag.request_help(a, statement, reason, actor)
            push_flash("info", f"Ticket #{esc_id} sent to the e-Seva operator queue, with your message and what Accord "
                               "understood. An operator can check your documents and correct the record.")
            st.rerun()

    with st.expander("Why? Rule-by-rule trace"):
        tr = "".join(f'<div class="tr">{pill(OUTCOME_PILL[r.outcome])}<span class="chip">{esc(r.clause)}</span>'
                     f'<div class="rt">{esc(r.text)}<br><small>{esc(r.explanation)}</small></div></div>'
                     for r in d.results)
        md(tr)
        md(f'<div class="note">Decided by fixed rules, with no AI involved. The search for the smallest change checked '
           f'{rep.searched} possibilities. {esc(scheme.disclaimer)}</div>')

    # ---- identity ----
    md('<div class="lbl">Apply on e-Seva</div>')
    if not vinfo:
        with st.container(border=True):
            reg_mobile = ag.eseva.mobile_for(cid)
            if reg_mobile:
                md(f'<div style="font-size:.9rem">First, confirm it\'s you: we\'ll send a one-time code to the mobile '
                   f'on record (+91 ••••••{esc(reg_mobile[-4:])}).</div>')
                mobile, via = reg_mobile, "registered"
            else:
                md('<div style="font-size:.9rem">New applicant: enter your 10-digit mobile number to receive a one-time code. '
                   'This number is not on record yet, so it proves you control this phone, not who you are.</div>')
                mobile, via = st.text_input("Mobile number", key=f"mob:{cid}", max_chars=10).strip(), "entered"
                if mobile and not valid_mobile(mobile):
                    st.error("Enter a valid 10-digit Indian mobile number (starts with 6, 7, 8 or 9).")
            c1, c2, c3 = st.columns([1, 1.4, 1])
            if c1.button("Send code", key=f"otp:{cid}", disabled=not valid_mobile(mobile or "")):
                code, msg = ag.eseva.send_otp(cid, mobile)
                ag.audit.log("otp_sent" if code else "otp_refused", cid, actor="e-seva", to=f"••••{mobile[-4:]}", msg=msg)
                if code:
                    ss["sms"][cid] = (mobile, code, via)
                else:
                    st.error(msg)
            if cid in ss["sms"]:
                m_, code, via_ = ss["sms"][cid]
                md(f'<div class="sms">Simulated SMS to ••••{esc(m_[-4:])}: your e-Seva code is <b>{esc(code)}</b></div>')
                entered = c2.text_input("Enter code", key=f"code:{cid}", max_chars=6, label_visibility="collapsed",
                                        placeholder="6-digit code")
                if c3.button("Verify", key=f"ver:{cid}"):
                    ok, msg = ag.eseva.verify_otp(cid, entered)
                    ag.audit.log("otp_verified" if ok else "otp_failed", cid, actor=f"citizen:{cid}", msg=msg)
                    if ok:
                        ss["verified"][cid] = via_
                        ss["sms"].pop(cid, None)
                        push_flash("ok", "Identity verified.")
                        st.rerun()
                    else:
                        st.error(msg)

    # ---- gates: technical for operators, plain checklist for applicants; always recomputed ----
    ok_key = f"ok:{key}:{ss['ok_n']}"
    approved_now = bool(ss.get(ok_key))
    gates = ag._gates(cid, sid, a.facts, a.report, approved_now, applicant_actor)
    html_g = ""
    for g in gates:
        gid, _, gname = g.name.partition(" ")
        waiting = gid == "G5" and not g.passed
        cls = "g" if g.passed else ("a" if waiting else "r")
        if plain:
            state = "Done" if g.passed else ("Waiting" if waiting else "Not yet")
            html_g += (f'<div class="gate {cls}"><span class="gname" style="width:220px">{esc(GATE_PLAIN[gid])}</span>'
                       f'<span class="gdet">{esc(g.detail)}</span><span class="gstate">{state.upper()}</span></div>')
        else:
            state = "PASS" if g.passed else ("WAITING" if waiting else "BLOCKED")
            html_g += (f'<div class="gate {cls}"><span class="gid">{esc(gid)}</span><span class="gname">{esc(gname.capitalize())}</span>'
                       f'<span class="gdet">{esc(g.detail)}</span><span class="gstate">{state}</span></div>')
    md(html_g)
    others_ok = all(g.passed for g in gates if not g.name.startswith("G5"))
    st.checkbox("I approve Accord filing this application on my behalf. I can withdraw it until it is processed.",
                key=ok_key, disabled=not others_ok)
    if st.button("Submit application", type="primary", disabled=not (others_ok and approved_now)):
        a_live = ag.assess(cid, sid, statement, confirmations=confirm, corrections=corrections, use_llm=use_llm,
                           actor=applicant_actor)
        r = ag.submit(a_live, approved=True, actor=applicant_actor)
        push_flash("ok" if r["ok"] else "err", r["message"])
        ss["ok_n"] += 1
        st.rerun()
    if not others_ok:
        md('<div class="note">The application can be submitted once every item above is done. Accord explains '
           'anything, but it only submits confirmed details for a verified applicant.</div>')

# ----------------------------------------------------------------- applications
elif page == "Applications":
    c1, c2 = st.columns([1, 2])
    if operator_actor and c1.button("Run end-of-day processing", help="The e-Seva officer decides on all submitted applications."):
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
            cols[1].write(f"{(ag.eseva.registry.get(app.citizen_id) or {}).get('name', app.citizen_id)}")
            cols[2].markdown(pill(APP_PILL[app.status]), unsafe_allow_html=True)
            cols[3].caption(app.officer_note or datetime.fromtimestamp(app.created_at).strftime("Filed %d %b, %H:%M:%S"))
            if app.status == "submitted" and cols[4].button("Withdraw", key=f"w:{app.app_id}"):
                v_ = ss["verified"].get(app.citizen_id)
                who = operator_actor or Actor("citizen", app.citizen_id, app.citizen_id if v_ else None, v_ or "registered")
                r = ag.withdraw(app.app_id, actor=who)
                push_flash("ok" if r["ok"] else "err", r["message"])
                st.rerun()

# ----------------------------------------------------------------- operator queue
elif page.startswith("Operator queue") and operator_actor:
    md('<div class="note" style="margin-top:0">Where "ask a human" goes. Each ticket carries the applicant\'s own words, '
       'what Accord understood and what it couldn\'t. After checking the documents, correct the record (logged with your '
       'note) and the case is re-decided immediately.</div>')
    items = ag.eseva.escalations()
    if not items:
        md('<div class="note">Queue is empty.</div>')
    for e in items:
        try:
            det = json.loads(e["detail"])
        except (TypeError, ValueError):
            det = {"summary": e["detail"]}
        s_ = SCHEMES.get(e["scheme_id"])
        with st.container(border=True):
            md(f'<span class="chip">#{e["id"]}</span>{pill(("a", "Open") if e["status"] == "open" else ("g", "Resolved"))} '
               f'<b>{esc(e["reason"].replace("_", " ").capitalize())}</b> · '
               f'{esc((ag.eseva.registry.get(e["citizen_id"]) or {}).get("name", e["citizen_id"]))} ({esc(e["citizen_id"])}) · '
               f'{esc(e["scheme_id"].upper())}<div class="note">{esc(det.get("summary", ""))}</div>')
            if det.get("message"):
                md(f'<div class="lbl" style="margin:10px 0 4px">Applicant wrote</div>'
                   f'<div class="sms" style="color:var(--text)">{esc(det["message"])}</div>')
            if det.get("could_not_read") or det.get("unclear"):
                lines = [f'Couldn\'t read: {esc(", ".join(det.get("could_not_read", [])))}'] if det.get("could_not_read") else []
                lines += [f'Unclear: <b>{esc(k)}</b>: {esc(v)}' for k, v in det.get("unclear", {}).items()]
                md('<div class="banner a">' + "<br>".join(lines) + '</div>')
            if det.get("accord_read"):
                rows = "".join(f'<tr><td>{esc(k)}</td><td><b>{esc("—" if v[0] is None else v[0])}</b></td>'
                               f'<td>{pill(STATUS_OP.get(Status(v[1]), ("n", v[1])))}</td><td class="muted">{esc(v[2])}</td></tr>'
                               for k, v in det["accord_read"].items())
                md(f'<div class="lbl" style="margin:10px 0 4px">What Accord understood</div>'
                   f'<table class="t"><tr><th>Detail</th><th>Value</th><th>Status</th><th>Note</th></tr>{rows}</table>')
            if e["status"] == "resolved":
                md(f'<div class="note">Resolved by {esc(OPERATORS.get(e["resolved_by"], {}).get("name", e["resolved_by"]))}: '
                   f'{esc(e["resolution"])}</div>')
            elif s_:
                md('<div class="lbl" style="margin:12px 0 4px">Correct the record after checking documents</div>')
                fields = [f.name for f in s_.fields]
                pref = det.get("conflict_fields") or []
                fsel = st.selectbox("Detail to correct", fields,
                                    index=fields.index(pref[0]) if pref and pref[0] in fields else 0,
                                    format_func=lambda n: s_.field(n).label, key=f"of:{e['id']}")
                fobj = s_.field(fsel)
                with st.form(f"ovr:{e['id']}:{fsel}", border=False):
                    if fobj.kind in (Kind.BOOL, Kind.ENUM):
                        opts = list(fobj.domain)
                        val = st.selectbox("Correct value", opts, key=f"ov:{e['id']}:{fsel}",
                                           format_func=lambda x: {True: "Yes", False: "No"}.get(x, x))
                    else:
                        raw = st.text_input("Correct value", key=f"ov:{e['id']}:{fsel}")
                        val = None
                        if raw.strip():
                            try:
                                val = int(float(raw.replace(",", ""))) if fobj.kind == Kind.INT else float(raw)
                            except ValueError:
                                val = None
                    note = st.text_input("What did you check?", key=f"on:{e['id']}",
                                         placeholder="e.g. Saw income certificate dated 12 Dec 2025 (no. NV/IC/4471)")
                    b1, b2 = st.columns(2)
                    do_fix = b1.form_submit_button("Correct record", type="primary")
                    do_close = b2.form_submit_button("Resolve ticket with this note")
                    if do_fix:
                        if val is None:
                            st.error("Enter a valid value.")
                        else:
                            ok, msg = ag.override_fact(e["citizen_id"], fsel, val, note, operator_actor, e["id"])
                            if ok:
                                push_flash("ok", msg + " The case has been re-decided.")
                                st.rerun()
                            st.error(msg)
                    if do_close:
                        ok, msg = ag.resolve(e["id"], note, operator_actor)
                        if ok:
                            push_flash("ok", msg)
                            st.rerun()
                        st.error(msg)

# ----------------------------------------------------------------- audit
elif page == "Audit log":
    show_all = st.checkbox("Include every assessment", key="show_assess")
    rows = [{"Time": datetime.fromtimestamp(r["ts"]).strftime("%H:%M:%S"), "Who": r["actor"], "Event": r["event"],
             "Applicant": r["citizen_id"], "Detail": r["detail"]} for r in ag.audit.rows(300)
            if (r["event"] != "assess" or show_all) and (operator_actor or r["citizen_id"] in ("", cid))]
    md('<div class="note" style="margin-bottom:8px">Every confirmation, decision, action, timeout, ticket, record '
       'correction and withdrawal, with who did it. Applicants see their own entries; operators see everything.</div>')
    st.dataframe(rows, use_container_width=True, hide_index=True)

else:
    with open(os.path.join(ROOT, "RULEBOOK.md")) as fh:
        st.markdown(fh.read())
