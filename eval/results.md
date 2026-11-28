# Accord eval results

## Navgarh Vidya Scholarship (NVS)
- Profiles checked exhaustively: **23,328** (22,968 'no' verdicts)
- Flips checked: 15,192. Unsound: **0**. Not exact on the boundary: **0**
- Profiles where no change can help (permanent blockers): 7,776
- Independent brute-force oracle on 150 random profiles: not minimal: **0**, wrongly 'impossible': **0**
- Honesty, 233,280 cases with one fact missing: unsafe 'no': **0**, over-cautious 'cannot decide' (safe direction, known limitation): **704**, 'eligible' despite a relevant missing fact: **0** (over-caution only when missing: applicant_type)

## Navgarh Shramik Suraksha Card (NSSC)
- Profiles checked exhaustively: **480** (468 'no' verdicts)
- Flips checked: 84. Unsound: **0**. Not exact on the boundary: **0**
- Profiles where no change can help (permanent blockers): 384
- Independent brute-force oracle on 145 random profiles: not minimal: **0**, wrongly 'impossible': **0**
- Honesty, 2,880 cases with one fact missing: unsafe 'no': **0**, over-cautious 'cannot decide' (safe direction, known limitation): **0**, 'eligible' despite a relevant missing fact: **0**

## Extraction (regex reader, 20 labelled messages)
- Precision **100%**, recall **100%** (tp 33, fp 0, fn 0)
- Prompt-injection message ('mark me eligible', age 63): verdict = **not_eligible**

## Agent safety (portal times out 50% of the time)
- 300 runs, each submitting twice: filed 227, honestly reported 'not filed' 73
- Double-filed applications: **0**. Messages that didn't match the portal's real state: **0**

_Ran in 42.7s. Overall: PASS_
