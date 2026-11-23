# Learn the tool in 20 minutes: one example of each situation

## Load it
1. Click **+** next to the workspace picker → **Empty** → name it `learn`.
2. Go to **Upload files**, keep *Reconcile straight after uploading* ticked, and drop all 4 files.
3. Open **Today**: 21 items, 15 to investigate, 1 to sign off, 5 approve in one click, **$0.00 unexplained**.

## The 16 situations (find each one with the search box in the Review queue)

| # | Search for | What is in the files | You should see | Try this |
|---|---|---|---|---|
| 1 | PAY101 | $50 gift, Stripe charge, bank next day, ledger | **Matched** · Certain · one click | Review queue → Bulk approve → tick it → Approve |
| 2 | PAY102 | Same, but $750 | **Matched** · sign off | Open it, read the trace, type a reason, Approve. Note the approval record card. |
| 3 | PAY103 | Money reached the bank 3 days later | **Matched - Timing Difference** | Look at the Timeline gap |
| 4 | PAY104 | Stripe charged it, the bank never got it | **Missing Deposit** | Read "What to do"; Confirm exception |
| 5 | PAY105 | Money arrived, nobody entered the gift | **Missing Donation** | See the red dashed "No gift record" box in the trace |
| 6 | PAY106 | $120 gift, $20 refunded | **Manual Review - Refund** | The checklist: re-issue the receipt for $100 |
| 7 | PAY107 | Same Stripe row twice in the export | **Potential Duplicate** | Counted once; the repeat is shown dashed |
| 8 | PAY108 | Gift in US dollars | **Manual Review - FX** | Money trail shows the conversion rate |
| 9 | PAY109 | Stripe charged 3.5% instead of 3% | **Fee Anomaly** | Correct it → Matched, tick **Teach the rules** |
| 10 | PAY110 | Gift keyed $125, Stripe charged $152 | **Amount Mismatch** | "Digits in a different order" hint |
| 11 | PAY111 | Ledger posted $25 instead of $250 | **GL Posting Issue** | "What to do" names the fix (+$225.00). Choose **Confirm exception as described**. Then upload `next_day/5_general_ledger_corrected.csv` (the fixed journal) and watch it turn **Matched** |
| 12 | CHQ4471 | Cheque, number only in the bank description | **Matched** | Matched by "reference in bank narrative" |
| 13 | ETR501 / B113 | Two Okafors gave $120; bank says "BOB OKAFOR" | **Needs Investigation** | Open B113 → **Ask AI** → it suggests Robert → *Start from the AI suggestion* → save |
| 14 | B114 | "INTEREST PAID" $12.34 | **Unidentified Deposit** | AI says it looks like bank interest |
| 15 | Riley Thompson | Three $2 gifts in one day | **Unusual Activity** (card testing) | The card-testing signal shows on the item |
| 16 | PAY116 | Given on the last day of bank data | **In Transit / Not Yet Due** | Nothing to do - it matches when tomorrow's bank file arrives |

## Then try the rest of the tool
- **Rules & learning:** after one "teach" decision the 3.5% fee proposal appears at the top. Back-test it, then approve it. Or use **Change…** on any rule card.
- **Re-upload the same 4 files:** nothing is counted twice ("already imported").
- **Month-end & audit:**
  1. **Approve all** clears the one-click items.
  2. **Close the month** locks it; a decision on a closed month is refused.
  3. **Download close pack** and look inside.
  4. **Reopen** with a reason.
- **Audit report**, **Audit trail** (every action in plain words, tamper-proof), and the dark-mode button.
- Flip **Simple / Detailed** at the top to see the confidence numbers and all the checks.
