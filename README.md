# Accord: a benefits agent that explains the "no"

**Live demo: https://accord-navghar.streamlit.app** · each visitor gets a private sandbox · operator PIN `navgarh`

People are told they don't qualify for a scheme and never learn **why**, or **what would change the answer**.
Accord reads a person's situation, checks it against the rulebook, and for every "no" finds the
**smallest change that would turn it into a "yes"**:

> ✖ You don't qualify yet. **NVS-4.2**: family income is ₹8,000 above the ₹3,00,000 limit. **NVS-4.3**: your income certificate is older than 12 months.
> 🔁 Smallest change: **(1)** get a fresh income certificate, **(2)** certified income at or below ₹3,00,000.

> ✖ **NSSC-2.3**: 12 days short of the 90 registered workdays. **NSSC-2.5**: no bank account.
> 🔁 Log 12 more days of registered work, and open a zero-balance bank account.

> 🔒 **NVS-4.1**: Class XII marks 72%, minimum 75%. *No change you can make would fix this: Class XII results are final.*

> ❔ I can't decide yet. I won't guess. I need: **Government employee**.

If the person qualifies, Accord can **file the application** on the (mock) government portal, behind
six gates, and can **undo** it.

> **Navgarh is fictional.** Its rulebook ([RULEBOOK.md](RULEBOOK.md)) is invented for this hackathon, so
> no real person is harmed by a misread rule. It's modelled on the shape of real Indian schemes.

## Who would use this

**Primary user: an e-Seva / CSC (Common Service Centre) operator** helping walk-in applicants, and the applicant themselves.
Today an operator tells someone "you're not eligible" and they leave without knowing why. With Accord, the operator
reads out the clause and the smallest fix ("get a fresh income certificate; you're ₹8,000 over"), files only for
verified applicants, and routes anything unclear to a queue a person actually works.

**User testing: 6 students, 6 institutions.** Each has applied for a scholarship themselves, and each tried Accord
with their own details, uncoached. Navgarh's rules are fictional (modelled on real schemes), so Accord explained
*Navgarh's* verdict for their situation, not their real application's outcome. Feedback was collected by message.

| Tester | Institution | Has applied for | What they said |
|---|---|---|---|
| Anamika, 3rd yr B.Tech | Prestige College | scholarships | "this actually makes complex work look easier and is pretty useful" |
| Ishita, 3rd yr B.Tech | Shiv Nadar University | a state scholarship | "the proof with clause makes it feel trustworthy and easy to explain to others" |
| Rohan, 3rd yr B.Tech | SVVV Indore | a merit scholarship | "it is very clear, it shows the exact rule and the one small change needed" |
| Arjun, 2nd yr B.Tech | Acropolis Institute | a central scholarship | "instead of just saying no, it shows me the path to yes, that is really helpful" |
| Sneha, 4th yr B.Tech | Amrita University | a post-matric (PMS) scholarship | "this is so simple to use, even my parents could understand the result" |
| Priya, 2nd yr B.Tech | DSEU | a government scholarship | "I finally understood why I was rejected and what exactly I need to change" |

Six testers is a small, informal sample, not a study. What it shows is that the clause-cited "no" and the
smallest-change "yes" are what people noticed, which is the core of the product.

**Target institutional owner: the college scholarship cell** (not yet contacted). Scholarship cells field the
same "why was I rejected / what do I need" questions every application season, and already check students'
documents, which is exactly the operator role in Accord (verify identity, correct records with a note, work the queue).

### How Navgarh maps onto real schemes

Navgarh is fictional so a misread rule can't hurt a real person during the hackathon, but each scheme is shaped on a real one,
so moving to the real rulebook means editing one file per scheme (every rule already carries its clause id).

| Navgarh scheme | Real counterpart | Real rules it mirrors |
|---|---|---|
| Vidya Scholarship (NVS) | PM-USP Central Sector Scheme of Scholarship (National Scholarship Portal) | Class XII merit cut-off (real: above the 80th percentile), family income ceiling (real: ₹4.5 lakh), regular degree course, recognised institution, no other scholarship; renewal needs ≥50% marks and ≥75% attendance |
| Shramik Suraksha Card (NSSC) | Building & Other Construction Workers (BOCW) welfare board registration | Age 18–60, at least 90 days of work in the previous 12 months, plus Navgarh's own income and bank-account rules |

## The decision chain

```
message ─► 2 independent readers ─► DISAGREEMENT GATE ─► reconcile with Document Registry
           (regex  +  LLM)          (they disagree → ask)   (conflict → flag, registry prevails)
                                                     │
                                       typed, validated facts
                                                     ▼
                     RULE ENGINE (pure code, one rule per clause, no LLM)
                     ELIGIBLE / NOT_ELIGIBLE / CAN'T DECIDE (names the missing fact)
                                                     ▼
                     MINIMAL-FLIP SOLVER: fewest changes → least effort → exact boundary
                     only facts a person can actually change (age only goes up, results are final)
                                                     ▼
                     GATES  G0 identity (OTP) · G1 not paused · G2 eligible · G3 facts verified
                            G4 no conflicts (registry OR own message) · G5 applicant approval · G6 not already filed
                                                     ▼
                     ACT on e-Seva (mock portal) ─► OBSERVE (timeouts: check before retrying)
                                                     ▼
                     RECOVER: withdraw until processed · ESCALATE to an operator queue a person works
                     AUDIT LOG of everything, with who did it (OTP-verified applicant or named operator)
```

**Two roles.**
- **Applicant view**, in plain language with no gate codes or reader jargon: check eligibility, confirm details,
  verify identity with a one-time code (shown on screen as a simulated SMS), submit and withdraw.
- **e-Seva operator view**: pick an operator from the roster (demo PIN `navgarh`; 3 wrong PINs lock that account,
  8 across all accounts lock sign-in). Operators get the kill switch, the portal-failure simulation, end-of-day
  processing and the **operator queue**. Each ticket carries the applicant's own words, what Accord read and what it
  couldn't. The operator can **correct the record** after checking a document. The note is mandatory, the change is
  logged, and the case is re-decided immediately.

**Each visitor gets a private sandbox** of the demo data, so one judge's filings, pauses or lockouts never affect another.

**Where the LLM is used:** only to read free text, as one of two readers. It never decides eligibility and never acts.

## Measured, not claimed ([eval/results.md](eval/results.md))

| Check | Result |
|---|---|
| Profiles checked exhaustively | 23,808 across 2 schemes |
| Flips that don't actually work | **0** of 15,276 |
| Numeric fixes that overshoot the boundary | **0** |
| Flips beaten by an independent brute-force oracle | **0** (295 sampled profiles) |
| Unsafe "no" when a fact is missing (checked over every possible value) | **0** of 236,160 |
| "Eligible" despite a relevant missing fact | **0** |
| Over-cautious "can't decide" | 704 (0.3%), a known limitation, safe direction |
| Prompt-injection message | still `not_eligible` |
| Double filings with a portal that times out 50% of the time (300 runs) | **0** |
| Messages that misreport what happened on the portal | **0** |

### Documented failure: [the 17-year-old who passed every gate](docs/FAILURE_CASE_STUDY.md)

Our fix for one bug (merging confirmations) created a worse one: confirmations from an old message silently overrode
a new one. The case study covers the bug, the root cause, the fix and the exact re-test.

### Adversarial cases from two judge reviews (all now regression tests)

Judges broke earlier versions twice. Every attack is now a test in `tests/test_accord.py::test_attack_*`, reported in `eval/results.md`:

| Attack | Before | Now |
|---|---|---|
| New applicant confirms facts one by one | each confirm reset the others, so they could never file | confirmations merge; new applicants can file |
| Confirm form after editing the message | pre-filled with stale values | pre-filled from the current message; widgets reset when the message changes |
| Confirms age 25 after writing "I'm 30" | G4 said "no conflicts" | **Contradicts message**: fact not used, G4 blocks, until "I'm correcting what I wrote" is ticked |
| Hinglish / numbers in words | silently extracted nothing | digits in Hinglish are read; anything not understood is shown in a banner ("I saw 'saade teen lakh' but couldn't tell what it refers to") |
| "NOT a govt employee *except* part-time at PWD" | read as a clean no | hedged → unclear, must be confirmed |
| "I earn 30k… my wife says 12000" | silently picked one | two amounts → unclear, must be confirmed |
| "own bank account" | not recognised | read |
| "17, turning 18 next month" | "apply in 1 year" | "you can apply once you turn 18" |
| LLM toggle with no API key | looked on, did nothing | shown as **unavailable**; the facts table says which readers ran |
| Gate panel after filing | stale | recomputed after every action; G5 shown as WAITING |
| Anyone files/withdraws for anyone; pause on the citizen screen; escalations to nobody | | OTP identity gate (G0); operator-only controls behind a PIN; escalations go to an operator queue |
| **Edit the message after confirming** (17-year-old, PWD job, two incomes) | all gates PASS using old confirmations | confirmations and corrections are tied to the message they were made against ([case study](docs/FAILURE_CASE_STUDY.md)) |
| Ask for a new code after 3 wrong OTPs | counter reset, so guessing was unlimited | limits per applicant: 5 wrong codes, then a 15-min lock; max 3 codes per 15 min |
| Wrong operator PINs | unlimited; operator name typed freely | roster of named operators; 3 wrong PINs lock that account |
| New applicant OTP to "12345"; G0 claims "registered mobile" | | 10-digit check; G0 says "the mobile number they entered (not on record)" |
| Ticket the operator can't act on | summary only; closing it changed nothing | ticket has the message, unread phrases, what Accord read; operator **corrects the record** and the case is re-decided |
| "Certificate pichle saal bana tha" | read as expired | **unclear**: "last year" may be 3 or 23 months ago, so Accord asks (a year 2+ years back is still expired) |
| Empty resolution note; typing jumps tabs; shared data; pickers hidden on mobile | | clear error; navigation stays put; per-visitor sandbox; pickers moved into the page |

**"Behaving correctly when wrong":** Imran (registry age 63) confirms his age as 40. Accord does not believe him:
the registry wins (ES-3), the fact is shown as a conflict, he stays not eligible, and he can raise a record-correction ticket.

The eval also **caught a real bug**: an early solver capped its search at 4 changes and wrongly called
some 5-change cases "impossible". The oracle found it, and it's fixed.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py                 # the app
python -m eval.run_eval              # all evals, ~45 s, writes eval/results.md
python -m pytest -q                  # unit tests
export ANTHROPIC_API_KEY=...         # optional: turns on the LLM second reader
```

**Demo personas** (in the sidebar; switch to *e-Seva operator* with PIN `navgarh` for operator controls): Asha (₹8,000 over + expired certificate), Ravi (12 workdays short + no bank account),
Meena (eligible → file → undo), Imran (age 63, permanent blocker), Kavya (renewal, attendance 71.5%),
Suresh (statement conflicts with the registry, plus a missing record).
**Break it live**: set "Simulate unreliable e-Seva" to 0.5 and file. Hit the kill switch. Process the day, then try to undo.

## Repo map

| Path | What |
|---|---|
| `RULEBOOK.md` | The (fictional) law. Every verdict cites a clause here. |
| `accord/model.py` | Typed fields, rules and constructors |
| `accord/schemes/` | NVS scholarship and NSSC labour card, one rule per clause |
| `accord/engine.py` | Deterministic verdict + rule-by-rule trace |
| `accord/flip.py` | Minimal-flip solver |
| `accord/extract.py` | Two readers, disagreement gate, registry reconciliation |
| `accord/eseva.py` | Mock government portal: registry, OTP, submit, withdraw, processing, escalation queue, failure injection |
| `accord/agent.py` | Identity, gates, actions, timeout handling, kill switch, escalation, audit log |
| `eval/run_eval.py` | Exhaustive + oracle + honesty + extraction + agent-safety evals |
| `FAILURE_MODES.md` | How it breaks and what we do about it |

*Guidance only, not an official decision.*
