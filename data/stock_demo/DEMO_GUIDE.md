# Stock gifts and late money - two-file demo

## Steps
1. **+ New** → create an empty workspace.
2. **Files & runs** → drop `Day1_Sources.xlsx`. Bank data runs to 10 Nov.
   - Clean gifts are **Matched**: small ones go to *one click*, the $1,200 one to *sign off*.
   - The two gifts of shares are **Stock Gift - Pending Bank**: receipted at fair market value, not sold yet.
   - Gifts from 9-10 Nov are **In Transit** (not due yet); `PAY622` is a **Missing Deposit**.
   - The three GBP gifts are **Manual Review - FX** (no rate file).
3. Open `PAY610` → **Ask AI** (optional) → **Confirm** with **Teach** ticked. The GBP rate 1.72 is learned and applied: `PAY611` and `PAY612` turn **Matched**.
4. Drop `Day2_Sources.xlsx`: only bank and ledger lines - the broker's share-sale deposits and the late Stripe deposits. Bank data now runs to 17 Nov.
   - `STK1001` and `STK1002` turn **Matched** at whatever price the shares sold for. The gain / loss is shown and checked against the ledger.
   - `PAY620`, `PAY621` and the late `PAY622` turn **Matched**.
5. **Audit report**: the bank still reconciles to $0.00, with lines for the shares and their gain / loss.

## What happens to each item

| Look for | What it is | After day 1 | After teaching PAY610 | After day 2 |
|---|---|---|---|---|
| `PAY601` | Clean $60 Stripe gift | Matched (one-click) | Matched (one-click) | **Matched** (one-click) |
| `PAY602` | Clean $1,200 gift | Matched (sign off) | Matched (sign off) | **Matched** (sign off) |
| `PAY603` | Money arrived 3 days later | Matched - Timing Difference (one-click) | Matched - Timing Difference (one-click) | **Matched - Timing Difference** (one-click) |
| `PAY610` | UK gift in GBP, no rate file - teach this one | Manual Review - FX (investigate) | Matched (one-click) | **Matched** (one-click) |
| `PAY611` | Second GBP gift at the same rate | Manual Review - FX (investigate) | Matched (one-click) | **Matched** (one-click) |
| `STK1001` | 50 shares (C$4,250 on the gift date) | Stock Gift - Pending Bank (investigate) | Stock Gift - Pending Bank (investigate) | **Matched** (sign off) |
| `STK1002` | 5 shares (C$380 on the gift date), sold at a small loss | Stock Gift - Pending Bank (investigate) | Stock Gift - Pending Bank (investigate) | **Matched** (one-click) |
| `PAY620` | Given 9 Nov - deposit lands 11 Nov (day 2) | In Transit / Not Yet Due (investigate) | In Transit / Not Yet Due (investigate) | **Matched** (one-click) |
| `PAY621` | Given 10 Nov - deposit lands 12 Nov (day 2) | In Transit / Not Yet Due (investigate) | In Transit / Not Yet Due (investigate) | **Matched** (sign off) |
| `PAY622` | Given 2 Nov - money missing on day 1, arrives 11 Nov | Missing Deposit (investigate) | Missing Deposit (investigate) | **Matched - Timing Difference** (sign off) |

Learned in step 3: Use 1.7200 as the GBP to CAD rate when no documented rate is on file.

*Generated and checked against the engine by `scripts/make_stock_demo.py`.*
