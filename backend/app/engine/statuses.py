"""Status catalogue: plain-language meaning, recommended action and answer-key mapping."""
from __future__ import annotations

STATUSES: dict[str, dict] = {
    "MATCHED": {
        "label": "Matched", "category": "matched", "color": "#16a34a",
        "meaning": "All records agree once the processor fee is taken into account.",
        "action": "Confirm and approve.",
        "key_labels": ["Matched", "Matched - Fee"],
    },
    "MATCHED_TIMING": {
        "label": "Matched - Timing Difference", "category": "matched", "color": "#65a30d",
        "meaning": "Records agree, but the money settled later than the usual settlement time.",
        "action": "Confirm the deposit falls in the right period (cut-off) and approve.",
        "key_labels": ["Matched - Timing Difference"],
    },
    "INVALID_DATA": {
        "label": "Invalid Source Data", "category": "exception", "color": "#b91c1c",
        "meaning": "A value in a source file cannot be read - for example an impossible date (30 February) or text where an amount should be.",
        "action": "Correct the value in the source system and re-export; nothing is assumed about it until then.",
        "key_labels": ["Invalid", "INVALID"],
    },
    "STOCK_PENDING_SALE": {
        "label": "Stock Gift - Pending Bank", "category": "exception", "color": "#7c3aed",
        "meaning": "A gift of shares, receipted at its fair market value on the gift date. The shares have not been sold yet, so no money has reached the bank.",
        "action": "Nothing to fix - it matches by reference when the broker's sale proceeds arrive, at whatever price the shares sell for. Chase the broker if the sale is overdue.",
        "key_labels": ["Stock - Pending Sale"],
    },
    "DUPLICATE": {
        "label": "Potential Duplicate", "category": "exception", "color": "#9333ea",
        "meaning": "The same record appears more than once in an export. It has been counted only once.",
        "action": "Confirm the extra row is a repeated import, not a second real transaction.",
        "key_labels": ["Potential Duplicate"],
    },
    "DOUBLE_CHARGE": {
        "label": "Possible Double Charge", "category": "exception", "color": "#a21caf",
        "meaning": "The same donor appears to have been charged the same amount twice on the same day.",
        "action": "Check with the donor / Fundraise Up whether both gifts were intended; refund if not.",
        "key_labels": [],
    },
    "MISSING_DONATION": {
        "label": "Missing Donation", "category": "exception", "color": "#dc2626",
        "meaning": "Money was received but there is no donation record, so no donor can be receipted.",
        "action": "Find or create the gift record in the donor system before receipting.",
        "key_labels": ["Missing Donation"],
    },
    "MISSING_PROCESSOR": {
        "label": "Missing Processor Record", "category": "exception", "color": "#dc2626",
        "meaning": "A gift is recorded but the payment processor has no matching payment.",
        "action": "Check whether the payment failed or was declined; do not receipt until confirmed.",
        "key_labels": [],
    },
    "AMOUNT_MISMATCH": {
        "label": "Amount Mismatch", "category": "exception", "color": "#ea580c",
        "meaning": "The gift amount and the processor amount disagree.",
        "action": "Correct the wrong record (often a keying error in the donor system).",
        "key_labels": [],
    },
    "AMBIGUOUS": {
        "label": "Needs Investigation", "category": "exception", "color": "#0891b2",
        "meaning": "More than one record could be the match, and the rules cannot tell which.",
        "action": "Pick the right counterpart using the evidence and the AI suggestion, if present.",
        "key_labels": [],
    },
    "MISSING_DEPOSIT": {
        "label": "Missing Deposit", "category": "exception", "color": "#dc2626",
        "meaning": "The processor collected the money but it has not reached the bank within the expected time.",
        "action": "Check the processor payout report and contact the processor if funds are outstanding.",
        "key_labels": ["Missing Deposit"],
    },
    "IN_TRANSIT": {
        "label": "In Transit / Not Yet Due", "category": "reconciling", "color": "#2563eb",
        "meaning": "Collected recently; the deposit is not due yet based on the bank data loaded so far.",
        "action": "Record as a reconciling item / receivable and confirm next period.",
        "key_labels": [],
    },
    "CHARGEBACK": {
        "label": "Manual Review - Chargeback", "category": "exception", "color": "#b91c1c",
        "meaning": "The donor's bank disputed the payment and the funds were withdrawn.",
        "action": "Reverse the revenue, cancel any receipt, record the dispute fee.",
        "key_labels": [],
    },
    "PAD_RETURN": {
        "label": "PAD Returned (NSF)", "category": "exception", "color": "#b91c1c",
        "meaning": "A pre-authorised debit was returned by the donor's bank.",
        "action": "Reverse the gift, do not receipt, contact the donor.",
        "key_labels": [],
    },
    "REFUND": {
        "label": "Manual Review - Refund", "category": "exception", "color": "#d97706",
        "meaning": "Part or all of the gift was refunded.",
        "action": "Check the refund was authorised, the GL reversal is posted and the receipt is adjusted.",
        "key_labels": ["Manual Review - Refund"],
    },
    "FX": {
        "label": "Manual Review - FX", "category": "exception", "color": "#0d9488",
        "meaning": "The gift is in a foreign currency and was converted before deposit.",
        "action": "Confirm the conversion rate is documented and the GL is posted in CAD.",
        "key_labels": ["Manual Review - FX"],
    },
    "FEE_ANOMALY": {
        "label": "Fee Anomaly", "category": "exception", "color": "#ca8a04",
        "meaning": "The processor fee is different from the agreed fee schedule.",
        "action": "Check the processor's pricing (e.g. international or Amex surcharge).",
        "key_labels": [],
    },
    "DEPOSIT_VARIANCE": {
        "label": "Deposit Variance", "category": "exception", "color": "#ea580c",
        "meaning": "The bank deposit is different from what the processor said it would pay.",
        "action": "Compare with the processor payout detail; raise with the processor if unexplained.",
        "key_labels": [],
    },
    "PAYOUT_VARIANCE": {
        "label": "Payout Variance", "category": "exception", "color": "#ea580c",
        "meaning": "A batched payout does not equal the sum of the items it should contain.",
        "action": "Find the missing or extra item in the payout report.",
        "key_labels": [],
    },
    "UNIDENTIFIED_DEPOSIT": {
        "label": "Unidentified Deposit", "category": "exception", "color": "#be123c",
        "meaning": "Money arrived in the bank and nothing explains where it came from.",
        "action": "Investigate the source; hold in suspense until identified.",
        "key_labels": [],
    },
    "GL_ISSUE": {
        "label": "GL Posting Issue", "category": "exception", "color": "#7c3aed",
        "meaning": "The cash side reconciles but the general ledger posting is missing or wrong.",
        "action": "Correct the journal entry.",
        "key_labels": [],
    },
    "UNUSUAL": {
        "label": "Unusual Activity", "category": "exception", "color": "#e11d48",
        "meaning": "The records agree, but the pattern looks like an error or possible fraud.",
        "action": "Review the risk signals before approving.",
        "key_labels": [],
    },
}

MATCHED_STATUSES = {"MATCHED", "MATCHED_TIMING"}


def label(code: str) -> str:
    return STATUSES.get(code, {}).get("label", code)


def code_for_key_label(text: str) -> str | None:
    """Map an answer-key label (or code) to our status code."""
    if not text:
        return None
    t = text.strip()
    if t in STATUSES:
        return t
    for code, s in STATUSES.items():
        if t.lower() == s["label"].lower() or t.lower() in (x.lower() for x in s["key_labels"]):
            return code
    return None
