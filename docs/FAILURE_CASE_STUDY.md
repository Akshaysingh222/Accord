# Failure case study: the 17-year-old who passed every gate

This is a documented failure in our own system: what broke, why, how we fixed it, and how we proved the fix.
It was found by a judge reviewing a deployed build on 29 Nov 2026.

## 1. What happened

An earlier review had shown that applicants without a registry record could never file: each "Confirm" click
replaced the previous confirmations. We fixed that by **merging** confirmations. The merge opened a worse hole.

The reviewer's session, as new applicant NV-9999 applying for the Shramik Suraksha Card:

| Step | Message | What they did | What Accord did |
|---|---|---|---|
| 1 | "I'm 30, I earn ₹15,000 per month, 120 days of work, own bank account…" | Confirmed age **25**, ticked *"I'm correcting what I wrote"*, and confirmed the other facts | Correct: age 25 accepted as a deliberate correction |
| 2 | **Edited** to: "I am 17. I'm NOT a government employee *except I work part time at the PWD office*. I earn 30k but my wife says 12000…" | Nothing else | **Wrong.** Age showed *regex: 17, person: 25*, **"Corrected by you"**. Income and govt-job were flagged as unclear in the banner, but the table quietly used the old ₹15,000 and "no". G4 said "No conflicts". **G0–G6 all PASS. The Submit button was live.** |

The banner said "I won't pick one" while the verdict used one anyway. That is the opposite of failing honestly.

## 2. Root cause

Confirmations and the "correcting" tick were stored per applicant and scheme, **not per message**. When the message
changed, the old confirmations still counted as the newest, most trusted evidence:

- `reconcile()` let any confirmation beat the reader, unless it disagreed with the registry.
- The `corrections` set had no notion of *which message* it was ticked on, so a correction made against "I'm 30"
  also excused a disagreement with "I am 17".
- A fact the new message made *unclear* still used the old confirmed value, because the ambiguity check ran
  only for unconfirmed facts.

## 3. The fix

Every confirmation and correction now records the message it was made against (`message_id()`, a hash of the
normalised text). In `accord/extract.py::reconcile`:

| Situation | Result |
|---|---|
| Confirmed against **this** message, and it agrees with the message | Confirmed |
| Confirmed against this message, disagrees, "correcting" ticked **on this message** | Confirmed (a deliberate correction) |
| Confirmed, but the current message states a **different** value, with no correction ticked on this message | **Doesn't match what you wrote**: not used, G4 blocks |
| Confirmed against an **earlier** message, and the current message makes it **unclear** | **Doesn't match what you wrote**: must be confirmed again |
| Confirmed earlier, and the current message doesn't mention it | Still confirmed (nothing contradicts it) |

The confirm form now says so: *"Confirmations are kept, but only for this exact message."*

## 4. The re-test

`tests/test_accord.py::test_attack_stale_confirmations_do_not_override_a_new_message` replays the reviewer's
exact session:

1. On message A (age 30, with the correction to 25 ticked), the case is filable. This shows we didn't break the legitimate correction flow.
2. On message B (age 17, PWD "except", two incomes):
   - age is **Doesn't match what you wrote** (17 vs 25; the old correction no longer applies)
   - income is **Doesn't match what you wrote** (the new message is unclear, so the old ₹15,000 is not used)
   - government employee is **Doesn't match what you wrote** (the "except" makes it unclear, so the old "no" is not used)
   - `can_submit` is False, and `submit()` is refused even with approval

The test runs in CI with every other test, and its result is listed in `eval/results.md` under *Adversarial cases*.

## 5. What we learned

- **A fix can create a worse bug.** "Merge confirmations" was correct for the first bug and wrong as a rule. Every
  piece of evidence needs the context it was given in, here the exact message.
- **The UI and the decision must use the same evidence.** The banner (unclear) and the table (old value) disagreed.
  Both are now derived from the same `reconcile()` result.
- **A reviewer's exact session is the best test case.** We replayed it step by step instead of writing a
  simplified version.
