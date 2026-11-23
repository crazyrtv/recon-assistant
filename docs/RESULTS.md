# Results

## 1. Sample file (A1 Sample Data.xlsx)
| | Result |
|---|---|
| Outcome accuracy vs answer key | **20 / 20** |
| Links (expected Stripe + deposit ids) | **20 / 20** |
| Bridge (processor gross → bank) | $4,361.00 − $130.83 fees − $105.00 refunds − $776.00 missing = **$3,349.17 = bank total, $0.00 unexplained** |
| Work queue | 12 exceptions, 1 sign-off (D1034, $500), 7 bulk-approvable |

Issues the tool surfaces that the answer key does not:
- **GL never records the refunds** for D1021 / D1033 (revenue overstated by $105). Shown as a failed check.
- **GL books revenue for the 3 missing deposits** and for PAY9014, which has no donor record (receipting risk).
- **D1025 GL is posted in USD**, not CAD. The implied bank rate is 1.3600, with no documented rate on file.
- **"Matched - Fee" (D1002) vs "Matched" (D1001):** identical data (3% fee, 1-day settlement). Both map to *Matched* when scoring.
- The Key's definition of "Missing Deposit" describes a missing *donation*. The data and our outcome follow the expected Stripe/deposit columns.

## 2. Synthetic months (seed 21, generated and reconciled on a laptop)
| Gifts / month | Items | Engine time | Bulk | Sign-off | Exceptions | Fully right | Exceptions caught | Incorrect matches | Missed matches | Unexplained $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 1,041 | 0.1 s | 77.4% | 15.0% | 7.6% | 100% | 100% | 0 | 0 | 0.00 |
| 3,000 | 3,041 | 0.4 s | 83.4% | 14.0% | 2.7% | 100% | 100% | 0 | 0 | 0.00 |
| 10,000 | 10,049 | 1.5 s | 82.9% | 14.9% | 2.3% | 100% | 100% | 0 | 0 | 0.00 |
| 25,000 | 25,054 | 5.6 s | 81.1% | 16.6% | 2.3% | 99.99% | 99.96% | 1 | 2 | 0.00 |

The errors at 25k: a "STRIPE TRANSFER" batch with no payout id is explained by leaving out one $X item, but many identical $X items exist that day. Totals are right whichever one is picked. The engine picks one and **flags every look-alike** ("Identical items: n could be…"), and flagged items cannot be bulk-approved, so a person checks them. Across 5 further seeds at 3,000 gifts, 4 were 100% and 1 had the same identical-amount pair (flagged).

**Honest caveat:** the generator and the engine were written with the same understanding of the data, so this accuracy is an upper bound. It demonstrates the logic handles each edge case, not real-world accuracy. The next step is a pilot on anonymised real exports, scored against staff decisions (the Accuracy page also reports agreement with reviewer decisions).

## 3. Learning loop (scripted demo: `scripts/demo_learning.py`)
| Reviewer pattern (taught) | Proposal | Back-test |
|---|---|---|
| 4 × Stripe items settling in 5 days approved | Stripe max settlement 3 → 5 days | 4 items move from sign-off to bulk; accuracy unchanged |
| 4 × 3.5% Stripe fees corrected to Matched | Add Stripe fee tier 3.5% | Exceptions 81 → 77; agreement with reviewers 71% → 100%; **answer-key accuracy 100% → 99.9%** (the key still calls those fees anomalies), so the approver sees the trade-off before deciding |
| 6 × bank refs like `FUP-00500015` approved | Alias `^FUP0*(\d+)$ → PAY\1` | 3 items move from sign-off to bulk |
Approval by an approver (not the proposer) creates rule set v2 and re-runs the month. Calibration moved, for example, Fee Anomaly reliability 88% → 73% after 4 corrections.

## 4. Review effort and cost (assumptions)
Assumptions: staff $45/h. Manual baseline: 2 min per transaction + 20 min per exception. Assisted: 5 s per bulk item, 1 min per sign-off, 8 min per exception, 3 h/month upkeep. Hosting $25/month. AI: 2% of items × $0.04 (offline = $0). Setup 60 h.

| Gifts / month | Manual h | Assisted h | Hours released | Cash cost / month | Payback |
|---:|---:|---:|---:|---:|---:|
| 500 | 21 | 6.5 | 15 | $25 | 4.3 months |
| 3,000 | 127 | 24 | 103 | $27 | < 1 month |
| 10,000 | 422 | 73 | 349 | $33 | < 1 month |

- **Fixed costs:** hosting, maintenance. **Variable:** review time (≈ 85% bulk at seconds each), AI calls.
- **Hours released** is capacity for other finance work, *not* a cash saving. The cash cost is only hosting and AI.
- The baseline minutes are assumptions to confirm with WaterAid ("which mismatches take longest?"). Review time per decision is measured in the app (`review_seconds`) and shown once decisions exist.

## 5. Limitations
- Synthetic-only validation (see caveat). Real exports will need header aliases for their exact column names.
- Batches without payout ids rely on totals, guarded by processor keyword, uniqueness and flagged identical-item guesses.
- Name matching depends on the bank narrative. Nicknames and initials may need the AI or a person.
- FX checks need documented rates imported. Without them every FX item is a manual review, by design.
- The prototype picks users from a list; production uses Entra ID. SQLite suits a single finance team; Azure SQL for scale.
- Out of scope by design: posting to the GL, moving money, issuing receipts, connecting to live systems.
