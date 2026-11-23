"""What to do next, item by item.

A deterministic checklist built from the item's own facts (amounts, fees, flags, GL checks),
so a reviewer gets concrete guidance even when no AI is involved. Each step has a `done`
state when the evidence already shows it is handled.
"""
from __future__ import annotations


def _m(v: float | None) -> str:
    return "-" if v is None else f"${abs(v):,.2f}"


def build(status: str, money: dict, flags: list[dict], checks: list[dict], channel: str) -> list[dict]:
    m = money or {}
    codes = {f["code"] for f in flags}
    chk = {c["id"]: c for c in checks}
    gl_ref = chk.get("gl_refund")
    steps: list[dict] = []

    def step(text: str, why: str = "", done: bool = False, kind: str = "do"):
        steps.append({"text": text, "why": why, "done": done, "kind": kind})

    receipted_elsewhere = "external_receipt" in codes
    if status in ("MATCHED", "MATCHED_TIMING") and "stock_sale" in chk:
        sale = chk["stock_sale"]
        gain = round((sale.get("actual") or 0) - (sale.get("expected") or 0), 2)
        step(f"Approve - the shares were sold for {_m(sale.get('actual'))} against a receipted value of {_m(sale.get('expected'))}"
             f" ({'gain' if gain >= 0 else 'loss'} of {_m(gain)}{', booked in the ledger' if 'gl_gain' in chk else ''}).")
        step("The donor's receipt stays at the receipted value - the sale price does not change it.", kind="fact")
    elif status in ("MATCHED", "MATCHED_TIMING"):
        step("Approve - the gift, the payment, the bank and the ledger agree.", done=False)
        if status == "MATCHED_TIMING":
            step("Make sure the deposit date falls in the right month (cut-off).", "The money arrived later than usual.")
        if "unusual_lag" in codes:
            step("If this delay is normal for this channel, tick 'Teach the rules' so it is automatic next time.")
        if "large_gift" in codes:
            step("Thank-you / stewardship: large gift - let Philanthropy know.", kind="tip")
    elif status == "STOCK_PENDING_SALE":
        step("Nothing to fix yet: the shares have not been sold, so no money has reached the bank.")
        step("Receipt the donor at the fair market value on the gift date (not the later sale price).", "CRA rule for gifts of securities.", kind="fact")
        step("When the broker's deposit arrives it matches by the same reference, at whatever price the shares sold for.", kind="tip")
        step("Book the difference between sale proceeds and receipted value to Gain/Loss on Sale of Securities.", kind="tip")
    elif status == "IN_TRANSIT":
        step("Nothing to fix yet - the deposit is not due until after the bank data loaded so far.")
        step("It will match automatically when the next bank file arrives.", kind="tip")
    elif status == "REFUND":
        gross, refunds, fee = m.get("gross") or 0, -(m.get("refunds") or 0), -(m.get("fee") or 0)
        full = gross and abs(refunds - gross) < 0.01
        if fee and m.get("deposit") is not None and m.get("deposit") < 0:
            step(f"Expect the {_m(m.get('deposit'))} bank debit: the processor keeps its {_m(fee)} fee when a payment is refunded, "
                 f"so WaterAid is {_m(fee)} out of pocket. There is nothing to claim back.", "Stripe does not return processing fees on refunds.",
                 done=True, kind="fact")
        elif fee:
            step(f"The processor kept its {_m(fee)} fee - it is not returned on a refund.", kind="fact", done=True)
        step("Confirm the refund was authorised - who asked for it, and why.")
        if gl_ref:
            if gl_ref["result"] == "pass":
                step(f"Ledger reversal posted ({_m(gl_ref.get('actual'))}).", done=True)
            else:
                step(f"Post the ledger reversal of {_m(gl_ref.get('expected'))}: reduce Donation Revenue, credit the processor clearing account.",
                     "The refund is not in the general ledger yet.")
        if receipted_elsewhere:
            step("Receipt is handled by CanadaHelps - no WaterAid receipt to change.", done=True, kind="fact")
        elif full:
            step("Void the tax receipt for this gift (or don't issue one).", "CRA: no receipt can be issued for a refunded gift.")
        else:
            step(f"Re-issue the tax receipt for the reduced amount ({_m(gross - refunds)}).", "CRA: the receipt must match what was actually given.")
        step("Mark the gift as refunded in the donor system.")
        if "quick_large_refund" in codes:
            step("Large gift refunded within days - a known fraud pattern (stolen card: donate, then ask for a refund). "
                 "Check the refund went to the original card, contact the donor, and review the card in Stripe Radar.", kind="warn")
        if "over_refund" in codes:
            step("More was refunded than charged - check for a duplicate refund and ask the processor to reverse it.", kind="warn")
    elif status == "CHARGEBACK":
        step("The donor's bank pulled the money back and the processor charged a dispute fee.", kind="fact", done=True)
        step("Decide within the processor's deadline whether to contest (send the donation confirmation) or accept.")
        step("Reverse the revenue in the GL and expense the dispute fee.")
        step("Void the tax receipt.", "CRA: no receipt for money that was taken back.")
    elif status == "PAD_RETURN":
        step("The donor's bank returned the pre-authorised debit (often 'not sufficient funds').", kind="fact", done=True)
        step("Reverse the gift and do not receipt it.")
        step("Contact the donor to update their banking details or pause the monthly gift.")
    elif status == "MISSING_DEPOSIT":
        step(f"Look up this payment in the processor's payout report - which payout should it be in, and when?")
        step("If the payout is missing or short, open a ticket with the processor.")
        step("Keep it as a reconciling item until the money arrives.", kind="tip")
    elif status == "MISSING_DONATION":
        step("Find the gift in Fundraise Up / Raiser's Edge, or create it - money arrived but no donor is recorded.")
        step("Do not issue a receipt until the donor record exists.", "CRA: every receipt must trace to a donor.")
    elif status == "MISSING_PROCESSOR":
        step("Check the processor dashboard - the payment may have failed or been declined.")
        step("If it failed, cancel the gift in the donor system; if it exists, re-export the processor file.")
    elif status == "AMOUNT_MISMATCH":
        step("The processor amount is what was actually charged - correct the gift amount in the donor system.")
        step("Re-issue the receipt if one went out with the wrong amount.")
    elif status == "DUPLICATE":
        step("Confirm the extra row is a repeated export, not a second real payment. It is already counted once.")
    elif status == "DOUBLE_CHARGE":
        step("Same donor, same amount, same day - ask the donor whether both gifts were intended.")
        step("If not, refund the second charge and cancel its gift.")
    elif status == "FX" and (chk.get("payout_fx") or {}).get("result") == "fail":
        d = chk["payout_fx"]["detail"]
        if "not approved" in d:
            step("The rate used is not approved. Get the rate approved (or the conversion notice) before matching - a balancing deposit is not enough.", kind="warn")
        if "inverse" in d:
            step("The rate was applied the wrong way round. Ask the processor to correct the payout.", kind="warn")
        if "not in the FX evidence" in d or "no FX evidence" in d:
            step("Add the processor's conversion notice for this payout to the FX rates sheet, then re-run.")
        if "stale" in d or "outside the evidence" in d or "differs from the evidence date" in d:
            step("The rate is from a different day than the payout - get the rate for the payout date.")
        if "conversion fee was not deducted" in d or "rounded" in d or "expected " in d:
            step("Recalculate: source net x approved rate - conversion fee, rounded half up to the cent, and compare with the payout.")
        if "evidence is for" in d:
            step("The cited rate is for a different currency pair - find the right conversion notice.")
        step(f"Evidence check: {d}", kind="fact")
    elif status == "FX":
        fx = chk.get("fx") or {}
        exp_rate, got = fx.get("expected"), fx.get("actual")
        net, dep = m.get("expected"), m.get("deposit")
        if "wrong way round" in (fx.get("detail") or "") and exp_rate and net:
            step(f"The bank amount looks converted the wrong way round: at {exp_rate:.4f} expect about {_m(net * exp_rate)} CAD, "
                 f"the bank shows {_m(dep)} (as if divided instead of multiplied). Ask the bank / processor to correct the deposit.", kind="warn")
        elif fx.get("result") == "fail" and exp_rate and got:
            step(f"The conversion rate {got:.4f} is far from the expected {exp_rate:.4f}: check the deposit amount and currency with the bank.")
        elif fx.get("result") == "fail":
            step("Check the conversion rate against the Bank of Canada rate for that day.")
            step("If the rate is right, Confirm with 'Teach the rules' ticked - a reference rate for this currency is learned, "
                 "so other gifts at the same rate match automatically.", kind="tip")
        else:
            step("Check the conversion rate against the Bank of Canada rate for that day.")
        if "gl_currency" in chk and chk["gl_currency"]["result"] == "fail":
            step("Re-post the ledger entry in CAD (it was posted in the foreign currency).")
        step("Receipt in CAD using the rate on the day the gift was received.", "CRA requires the Canadian-dollar value.")
    elif status == "FEE_ANOMALY":
        step("Compare the fee with the processor's price list (international or Amex cards cost more).")
        step("If this rate is normal, correct to Matched and tick 'Teach the rules' - a new fee tier will be proposed.", kind="tip")
    elif status in ("DEPOSIT_VARIANCE", "PAYOUT_VARIANCE"):
        step("Open the processor's payout detail for this deposit and find the missing or extra item.")
        step("Raise any unexplained difference with the processor.")
    elif status == "AMBIGUOUS":
        step("Check the payer name on the bank deposit detail, then link the right record.")
        step("Use the AI suggestion as a starting point - you still confirm.", kind="tip")
    elif status == "UNIDENTIFIED_DEPOSIT":
        step("Identify the source (bank detail, Philanthropy for grants); post interest or grants to the right account.")
        step("Hold in suspense until identified.", kind="tip")
    elif status == "GL_ISSUE":
        # Name the exact correction from the failed ledger checks (expected vs what the ledger shows).
        what = {"gl_revenue": "revenue", "gl_fee": "processing fee", "gl_refund": "refund reversal"}
        for cid, name in what.items():
            ch = chk.get(cid)
            if ch and ch["result"] == "fail" and ch.get("expected") is not None:
                diff = round((ch["expected"] or 0) - (ch["actual"] or 0), 2)
                step(f"In the ledger, the {name} should be {_m(ch['expected'])} but shows {_m(ch['actual'])}: "
                     f"correct that journal, or post an adjusting entry of {'+' if diff > 0 else '-'}{_m(diff)} with the same payment reference.")
        if not steps:
            step("Correct the journal entry so revenue and fees match the gift and the processor.")
        step("Here: choose 'Confirm exception as described' and note the correcting journal - the item stays open until the ledger is fixed.", kind="tip")
        step("Upload the next ledger export: the corrected line replaces the old one (kept for audit) and this item turns Matched by itself.", kind="tip")
    elif status == "UNUSUAL":
        step("Review the risk signals before approving.", kind="warn")
        if "card_testing" in codes:
            step("Many tiny gifts from one donor in one day looks like card testing - refund, block in Stripe Radar, do not receipt.", kind="warn")
    if receipted_elsewhere and status not in ("REFUND",):
        step("CanadaHelps issues the receipt - do not issue a WaterAid receipt.", kind="fact", done=True)
    return steps
