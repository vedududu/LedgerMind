# Tuning log (practice set only)

The held-out set (evals/heldout.json) was committed before any run and is never used for tuning.

## Round 1 (2026-12-05)

**Practice run1:** 30/30 right. Confidence: HIGH 18, MEDIUM 1, LOW 3. All 3 LOW labels were reviewer alarms on right answers.
- P13, P22: "an account could have several owners" was a false alarm (every account has exactly one owner).
- P21: "accounts with 2 transactions on their last date are counted twice" was a real bug. The agent joined back
  on MAX(transaction_date), which gives a wrong total in 61 of 77 districts. Sumperk (P21) has no such ties,
  so the answer key could not see it.

**Changes:**
1. `schema_reader.py`, the note on `transactions`: current balance = one row per account (ROW_NUMBER by date,
   then transaction_id); never join back on the latest date; every account has at least one transaction.
2. `reviewer.py`: a short list of data facts (one owner per account, at most one loan and card per account,
   every account has transactions, several transactions can share a date).
3. `practice.json`: new question P31 (Beroun), the same shape as P21 but in a district with ties. Both tied
   accounts were checked with the balance chain, so the answer key is certain. The old agent got P31 wrong
   (2,036,667.60 instead of 2,044,842.00).

**Known limit:** the data has no time of day. For accounts with several transactions on their last date,
"the highest transaction_id is the latest" is a convention; in about half of the checkable cases it is not true.

**Practice run2:** 31/31 right (P31 included). Confidence: HIGH 18, MEDIUM 4, LOW 1.
- P13 LOW → HIGH; P21, P22 LOW → MEDIUM (only honest guesses listed); P31 right (MEDIUM).
- Labels still vary between runs: 5 of the 30 shared questions changed label (P13, P14, P17, P21, P22), but no
  answer changed. P17's new LOW: the reviewer read "last 7 days" as including today (2027-01-01); there is no
  data for that day, so both readings give 149.
- Cost: 54 AI calls, 67,746 tokens in + 10,938 out (about 9% more per question, for the new notes).

**Decision:** stop tuning after round 1. Every practice answer was right in both runs. What is left is label noise
from honestly vague words, and another round would risk fitting the practice set. Next: the held-out exam.