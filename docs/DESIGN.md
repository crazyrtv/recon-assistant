# Design

## The problem in one paragraph
Each donation leaves a trace in four places: the **gift record** (donor system), the **processor** (Stripe / CanadaHelps / PAD: gross, fee, net), the **bank** (what actually arrived) and the **general ledger** (what the books say). Reconciliation proves the four stories agree. Most differences are routine and explainable (fees, settlement delays, batched payouts). A few need judgement: duplicates, missing records, refunds, chargebacks, FX, GL errors, possible fraud. Staff time goes into preparing comparisons, not into the judgement. The assistant does the preparation and explains it. A person makes every decision.

## Data flow

```mermaid
flowchart LR
  subgraph Exports
    FU[Fundraise Up / Raiser's Edge] --> IMP
    PR[Stripe / CanadaHelps / PAD] --> IMP
    BK[Bank statement] --> IMP
    GL[General ledger] --> IMP
    FX[Bank of Canada rates] --> IMP
  end
  IMP[Import & standardise<br/>raw row kept + file/sheet/row<br/>content hash = idempotent] --> DB[(SQLite workspace)]
  DB --> ENG[Rule engine<br/>ordered link layers]
  ENG --> CHK[Checks + confidence<br/>+ fraud signals]
  CHK -->|unresolved| AI[AI assist<br/>advisory only]
  CHK --> RT{Route}
  AI --> RT
  RT -->|exception| REV[Reviewer screen]
  RT -->|>= sign-off value / lower confidence| REV
  RT -->|low value, high confidence| REV
  REV --> AUD[(Hash-chained audit)]
  REV --> OUT[Summary + Excel pack]
  REV -->|decisions + teach| LRN[Calibration + rule proposals]
  LRN --> BT[Back-test] --> APP{Approver}
  APP -->|new rule set vN| ENG
```

## Records and traceability
- `source_row` holds every original row verbatim (`raw_json`), with file, sheet, row number and a content hash. It is never updated.
- The canonical tables (`donation`, `processor_txn`, `bank_txn`, `gl_entry`) point back to `source_row`. Each record has a stable uid such as `proc:S5009#2` (second occurrence of S5009).
- **Idempotent imports:** a row's identity is *content + how many times that content appeared earlier in the same file*. Re-importing a file, or an overlapping export, adds nothing. A row repeated *inside* one export is kept and later flagged as a duplicate.

## Matching layers (strongest first)
| # | Rule | Score | Example |
|---|---|---|---|
| 0 | Reviewer link memory | 0.999 | A person linked deposit B to gift G last run |
| 1 | Same reference: exact / re-formatted / approved alias / found in bank narrative | 0.995–0.97 | `PAY9001`, `pay-9001`, `FUP-009001`, "MOBILE DEPOSIT CHQ#4471" |
| 2 | Payout id in the bank description | 0.98 | "STRIPE PAYOUT PO_1A2B…", "CANADAHELPS DISBURSEMENT CHD-2026-09A" |
| 3 | Reference typo + same amount + close date (same processor) | 0.88 | `PAY50O123` vs `PAY500123` |
| 4 | Name + amount + date window | 0.6–0.95 by name similarity | "INTERAC E-TRF FROM A ABARA" ↔ Avery Abara |
| 5 | Unique amount + date window | 0.80 | Unreferenced "STRIPE" deposit |
| 6 | Identical items (k deposits ↔ k items) | 0.72 | Two $85.21 charges, two $82.65 deposits |
| 7 | Batch total over a run of dates (processor must be named in the narrative). Up to three stray items may be excluded, only if the explanation is unique. | 0.90 | "STRIPE TRANSFER" = sum of 40 items on Sep 8 |
Anything left over becomes an ambiguous / unidentified / missing item for a person.

## Checks → outcome
Each check records expected vs actual and pass / warn / fail. The first applicable outcome in a configurable priority list wins:

Duplicate › Double charge › Missing donation › Missing processor record › Amount mismatch › Needs investigation (ambiguous) › Missing deposit › In transit › Chargeback › PAD return › Refund › FX › Fee anomaly › Deposit variance › Payout variance › Unidentified deposit › GL posting issue › Unusual activity › Matched (timing) › Matched.

Secondary problems (e.g. "refund not posted in the GL" on a Refund item) stay visible as failed checks and lower the confidence.

## Confidence (never unexplained)
`confidence = rule reliability × weakest link score − Σ penalties`
- **Rule reliability:** a prior per outcome (e.g. Matched 98%) updated by reviewer decisions as a Beta posterior: `(prior·k + accepted) / (k + reviewed)`, with k = 20.
- **Weakest link:** the score of the weakest rule used to join the records.
- **Penalties:** −15 points per failed check and −6 per warning that the outcome doesn't explain; −10 / −4 for high / medium risk signals.
The case screen shows each step. Routing uses the result: bulk needs ≥ 90%, under CAD 500, no risk signals.

## Human-in-the-loop guarantees
- Nothing is approved without a named person. Bulk approval is one click for many items but one logged decision per item, and only for low-value, high-confidence matches with no risk signal.
- Every exception and every match ≥ the sign-off value (default CAD 500, configurable) is decided individually.
- A reason is required for every individual decision.
- Decisions carry forward only while the evidence fingerprint (records + amounts) is unchanged.
- Rule changes need: a proposal → back-test → approval by an *approver* who did not propose it → a new rule-set version (diffable, reversible).
- The audit log is append-only and SHA-256 hash-chained. Any edit breaks the chain, and the UI reports it.

## The learning loop
| Generator | Learns from | Proposes |
|---|---|---|
| Settlement window | Approved "unusual delay" items, per processor | `settlement.<proc>.max_lag_days` |
| Fee tier | Fee anomalies corrected to Matched (fits pct + fixed) | `fees.<proc>.alternatives[]` |
| Reference alias | Approved matches where systems wrote the reference differently | `reference.aliases[]` (regex) |
| Rounding tolerance | Deposit variances accepted as Matched | `amount_tolerance` |
| Reviewer text (AI or parser) | Free-text reasons that state a rule ("Stripe settles within 5 days") | Validated patch on allowed settings only |
Proposals for the same change from different routes are merged. Support and evidence (who, which item, why) are shown with the proposal.

## Where AI is used, and where it is not
- **Not used** for matching, totals, outcomes or anything that can be expressed as a rule. Those are deterministic and explainable.
- **Used** for (a) items the rules cannot settle (ambiguous candidates, unidentified deposits, unexplained amount differences), giving a hypothesis, a suggested candidate and a checklist; and (b) turning reviewer reasons into structured rule proposals.
- **Guard rails:** advisory only; confidence capped at 60%; suggestions restricted to existing candidate records; only the item's own records are sent; labelled in the UI and the audit; offline heuristics by default; Claude via the Anthropic API (with server-side fallback on refusal) or Amazon Bedrock optional.

## Edge cases covered by the synthetic generator (per 3,000 gifts)
Clean per-transaction and batched Stripe payouts, batches without a payout id, CanadaHelps twice-monthly disbursements (one in transit, one with a missing export row), PAD monthly draws with NSF returns, cheques (reference in narrative), e-transfers (name matching, nicknames), timing differences, unusual delays, month-end cut-off, reference re-formatting, aliases, missing references, reference typos, identical interchangeable items, genuinely ambiguous items, fee anomalies, repeated rows in each source, second gift records, double charges, missing gift / processor / deposit, partial / full / multiple / over-refunds, chargebacks, FX within / outside tolerance / GL in foreign currency / no documented rate, keying errors, deposit variance, one-cent rounding, GL missing / wrong / double-posted / orphan journals, card testing, a large gift refunded quickly, a major gift, and unidentified deposits (interest, grant, misc). See `backend/app/synth.py`.

## Privacy & CRA
Only synthetic data is used. Donor names are needed only for e-transfer / cheque matching. In AI mode only that item's records are sent. Revenue without a donor record and gifts receipted by CanadaHelps are flagged, because receipting errors are a CRA concern. The tool never issues receipts.
