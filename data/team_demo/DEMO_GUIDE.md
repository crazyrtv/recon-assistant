# WaterAid reconciliation - team demo (one workbook, every outcome)

**File:** `WaterAid_Team_Demo.xlsx`: Donations, Processor, Bank, GL, Payouts, PayoutItems and FXRates sheets, 1-16 Oct 2026.

## Set up (1 minute)
1. Click **+ New** at the top and create an empty workspace, e.g. `team-demo`.
2. **Files & runs** → drop `WaterAid_Team_Demo.xlsx`. It reconciles straight away.
3. Open **Review queue**. Type the reference (e.g. `PAY220`) in the search box to jump to any case below.

## A 15-minute demo
1. **Today** - the four piles, readiness, and *every bank dollar accounted for*.
2. **Everyday:** open `PAY201` (one-click), then `CHQ4471` (cheque matched from the bank description).
3. **Something wrong:** `PAY220` (ledger $25 instead of $250 - *What to do* names the fix), then `PAY210` (missing deposit - dashed red box).
4. **Judgement:** `ETR501` → **Ask AI** → it picks Robert Okafor; *Start from the AI suggestion*.
5. **Teach once:** open `PAY260` → **Correct it** → Matched, tick **Teach**, save. `PAY261` turns Matched by itself. Then `PAY270` → **Confirm**, tick **Teach**: the GBP rate is learned and `PAY271/272` match. Same for `CHQ4480` (no ledger line per cheque) → `CHQ4481`. (Teaching on `PAY302` learns nothing on purpose - its rate is unapproved in the FX file, and the message says so.)
6. **Payouts & FX evidence:** `PO-280` (3 gifts, one deposit), `PAY300` (exact conversion), `PAY301` (rate applied the wrong way round).
7. **Risk & fraud** - each pattern says what it looks like and what to do; card testing (`PAY250`) can never be approved in one click.
8. **Donors** - Amara, Lucas and Priya are *Trusted* (monthly since August, every gift clean); download the list to thank them.
9. **Rules & learning** - the rules you just taught, with **Undo**. Finish on **Presentation**.

## Every case


### Everyday

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY201` | Clean $50 Stripe gift | **Matched** | one-click | One-click pile (small, every check passed) |
| `PAY202` | Clean $750 gift | **Matched** | sign-off | Sign-off pile: $500+ is always signed off individually |
| `PAY203` | Money arrived 3 days later | **Matched - Timing Difference** | one-click | Timeline shows the gap |
| `CHQ4471` | Cheque - number only in the bank description | **Matched** | one-click | Matched by 'reference in bank narrative' |

### Missing

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY210` | Stripe charged, money never reached the bank | **Missing Deposit** | investigate | Dashed red bank box in the trace |
| `PAY211` | Money arrived, nobody entered the gift | **Missing Donation** | investigate | Receipting risk: no donor record |
| `PAY212` | Gift and deposit, but no Stripe record | **Missing Processor Record** | investigate | Ask for the processor export |
| `B213` | Bank interest - not a donation | **Unidentified Deposit** | investigate | Ask AI: it recognises bank interest |
| `PAY214` | Given on the last day of bank data | **In Transit / Not Yet Due** | investigate | Nothing to do - matches when tomorrow's bank file arrives |

### Amounts

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY220` | Ledger posted $25 instead of $250 | **GL Posting Issue** | investigate | 'What to do' names the fix: +$225.00 |
| `PAY221` | Gift keyed $125, card charged $152 | **Amount Mismatch** | investigate | Hint: digits in a different order |
| `PAY222` | Bank deposit 50 cents short | **Deposit Variance** | investigate | Expected vs actual shown on the check |
| `PAY223` | Bank deposit one cent off | **Deposit Variance** | investigate | Exact to the cent - even 1 cent goes to a person |

### Refunds & duplicates

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY230` | $20 partial refund | **Manual Review - Refund** | investigate | Checklist: authorisation, ledger reversal, receipt |
| `PAY231` | Card holder disputed the gift (chargeback + $15 fee) | **Manual Review - Chargeback** | investigate | Evidence deadline and response steps |
| `PAY232` | Same Stripe row exported twice | **Potential Duplicate** | investigate | Counted once; both rows shown |
| `PAY234` | Same donor charged $100 twice on one day | **Possible Double Charge** | investigate | Ask the donor before receipting both |
| `PAY235` | Monthly pre-authorised debit bounced (NSF) | **PAD Returned (NSF)** | investigate | Steps: contact donor, reverse ledger, hold receipt |

### Judgement & risk

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `ETR501` | Two Okafors gave $120; bank says 'BOB OKAFOR' | **Needs Investigation** | investigate | Ask AI -> suggests Robert; 'Start from the AI suggestion' |
| `PAY250` | Three $2 gifts from one donor in a day | **Unusual Activity** | investigate | Card testing signal on the item |

### Teach once

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY260` | Stripe charged 3.5% (international card) | **Fee Anomaly** | investigate | Correct -> Matched, tick Teach: PAY261 fixes itself |
| `PAY261` | Same 3.5% fee - the twin | **Fee Anomaly** | investigate | Leave it: becomes Matched after you teach PAY260 |
| `PAY262` | Weekend payout: 5 days to the bank | **Matched - Timing Difference** | sign-off | Confirm, tick Teach: PAY263 moves to one-click |
| `PAY263` | Same 5-day payout - the twin | **Matched - Timing Difference** | sign-off | Leave it: speeds up after you teach PAY262 |
| `PAY270` | UK gift in GBP, no rate file | **Manual Review - FX** | investigate | Confirm with Teach: the 1.72 rate is learned, PAY271/272 match |
| `PAY271` | Another GBP gift at the same rate | **Manual Review - FX** | investigate | Leave it: matches after you teach PAY270 |
| `CHQ4480` | Cheque with no ledger line of its own (booked in a monthly summary) | **GL Posting Issue** | investigate | Confirm with Teach: CHQ4481 stops being flagged |
| `CHQ4481` | Another cheque with no ledger line - the twin | **GL Posting Issue** | investigate | Leave it: matches after you teach CHQ4480 |

### Payouts & FX evidence

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PO-280` | One bank deposit for a payout of 3 gifts (ledger posts the payout) | **Matched** | one-click | Trace shows the 3 charges feeding one deposit |
| `PO-290` | Payout lists the same charge twice | **Payout Variance** | investigate | Check: 'Payout lists each charge once' fails |
| `PAY300` | US$500 converted at the approved rate, less a $1.50 fee | **Matched** | sign-off | Check: exact to the cent, round half up |
| `PAY301` | Rate applied the wrong way round | **Manual Review - FX** | investigate | 'What to do': rate applied the wrong way round |
| `PAY302` | Rate not approved (draft notice) | **Manual Review - FX** | investigate | Balancing deposit is not enough without approval |

### Bad source data

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY310` | Stripe date is 30 February | **Invalid Source Data** | investigate | Never guessed: fix in the source and re-export |
| `PAY311` | Gift amount is text ('not-a-number') | **Invalid Source Data** | investigate | Shows the unreadable value and the row |

### Donors

| Look for | What it is | Outcome | Pile | Show / do |
|---|---|---|---|---|
| `PAY5010` | Amara Okonkwo - gives $25 every month since August | **Matched** | one-click | Donors page: Trusted - every gift reconciled cleanly |
| `PAY5309` | Jules Lindqvist also gave in September (October gift was partly refunded) | **Matched** | one-click | Donors page: Needs care - check in about the refund |
| `PAY5410` | Noah Fitzgerald's October gift never reached the bank | **Missing Deposit** | investigate | Donors page: Recurring - becomes Trusted once the deposit is found |

*This guide is generated together with the workbook, and every case above was checked against the engine (`scripts/make_team_demo.py`).*
