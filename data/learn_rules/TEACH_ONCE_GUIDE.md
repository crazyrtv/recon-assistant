# See the assistant learn a rule - 5 gifts, about 5 minutes

**The idea:** you correct one item and tick **Teach**.
The rule is learned and applied at once, so a second, identical item fixes itself, with nobody touching it.

| Gift | What it is | What you see on first run |
|---|---|---|
| PAY201 · $100 | Normal Stripe gift, 3% fee | **Matched** (for comparison) |
| PAY202 · $200 | International card, Stripe took **3.5%** | **Fee anomaly**. *You teach this one.* |
| PAY203 · $100 | Same 3.5% fee | **Fee anomaly**. *Leave it alone. It fixes itself in step 4.* |
| PAY204 · $80 | Weekend payout, money arrived after **5 days** | **Matched - timing**, needs a look. *You teach this one.* |
| PAY205 · $60 | Same 5-day payout | Needs a look. *Leave it alone. It fixes itself in step 6.* |

## Steps
1. Create a new empty workspace (**+ New** at the top).
2. **Files & runs** → drop all 4 CSVs (reconciles straight away).
3. **Review queue** → open **PAY202**.
   - Click **Correct it**, choose **Matched**, reason *"International card - Stripe charges 3.5%"*.
   - Tick **Teach** and save.
   - The message says the rule *"Accept Stripe fee tier 3.50%"* was learned and applied. **PAY203 is now Matched** - nobody touched it.
4. Open **PAY204** → **Confirm**, reason *"Weekend payouts take 5 days"*, tick **Teach**, save.
   - *"Allow up to 5 days to settle"* is learned; **PAY205** drops into the one-click pile.
5. **Rules & learning → What it has learned** lists both rules. **Undo** puts the rules back and re-checks everything.

Every change is versioned and recorded in the audit trail. In team mode (`RECON_TEAM_MODE=1`) a manager back-tests and approves each change instead, and never their own.
