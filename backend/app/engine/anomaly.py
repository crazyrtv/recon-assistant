"""Signals that a transaction may be an error or fraud (rule-based, explainable)."""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import median

from .matcher import Chain
from .params import money_tol


def detect(chains: dict[str, Chain], params: dict, to_cad) -> dict[str, list[dict]]:
    a = params["anomaly"]
    out: dict[str, list[dict]] = defaultdict(list)
    pay = [c for c in chains.values() if c.kind == "payment" and c.gifts]

    # Card testing: many tiny gifts from one donor on one day.
    by_donor_day = defaultdict(list)
    for c in pay:
        g = c.gifts[0]
        if g.amount <= a["card_testing_max_amount"]:
            by_donor_day[(g.donor, g.date)].append(c)
    for (donor, d), cs in by_donor_day.items():
        if len(cs) >= a["card_testing_min_count"]:
            for c in cs:
                out[c.key].append({"code": "card_testing", "severity": "high",
                                   "label": f"Possible card testing: {len(cs)} gifts of ${a['card_testing_max_amount']:.0f} or less from {donor} on {d}",
                                   "detail": "Fraudsters test stolen cards with tiny donations. Check the processor's risk report and refund / block if confirmed."})

    # Double charge: same donor, same amount, same day, different payment references.
    by_key = defaultdict(list)
    for c in pay:
        g = c.gifts[0]
        if g.amount > a["card_testing_max_amount"]:
            by_key[(g.donor, g.date, round(g.amount, 2), g.currency)].append(c)
    for k, cs in by_key.items():
        if len(cs) >= 2 and len({c.ref for c in cs}) == len(cs):
            cs = sorted(cs, key=lambda c: (c.gifts[0].nid))
            for c in cs[1:]:
                out[c.key].append({"code": "possible_double_charge", "severity": "high",
                                   "label": f"Same donor, amount and day as gift {cs[0].gifts[0].nid}",
                                   "detail": "The donor may have been charged twice (e.g. double-click). Confirm with the donor before receipting both."})
            out[cs[0].key].append({"code": "has_twin", "severity": "low",
                                   "label": f"{len(cs) - 1} other gift(s) with same donor, amount and day",
                                   "detail": "Shown for context; this is treated as the original."})

    # Velocity: one donor giving three or more (non-tiny) gifts in a single day.
    for (donor, d), cs in ((k[:2], v) for k, v in _by_donor_day(pay, a).items()):
        if len(cs) >= 3 and donor and not donor.startswith("Donor 0000"):
            for c in cs:
                out[c.key].append({"code": "donor_velocity", "severity": "medium", "label": f"{len(cs)} gifts from {donor} on {d}",
                                   "detail": "Several separate gifts from one donor in a day - check they are intended (or a recurring-gift error)."})

    amounts = []
    for c in pay:
        g = c.gifts[0]
        cad = to_cad(g.amount, g.currency, g.date)
        amounts.append((c, cad))
        if cad >= a["large_gift_cad"]:
            out[c.key].append({"code": "large_gift", "severity": "medium",
                               "label": f"Large gift (about ${cad:,.0f} CAD)", "detail": "Large gifts always need individual sign-off."})
        refunds = [p for p in c.procs if p.type == "Refund"]
        if refunds and cad >= a["quick_refund_min_cad"]:
            days = min((r.date - c.first_date()).days for r in refunds if r.date and c.first_date())
            if days <= a["quick_refund_days"]:
                out[c.key].append({"code": "quick_large_refund", "severity": "high",
                                   "label": f"Large gift refunded after {days} day(s)",
                                   "detail": "A common fraud pattern is a large gift on a stolen card followed by a refund request to a different account."})
        gross = sum(p.gross for p in c.charges)
        ref_total = -sum(p.gross for p in refunds)
        if refunds and ref_total > gross + money_tol(params):
            out[c.key].append({"code": "over_refund", "severity": "high",
                               "label": f"Refunded {ref_total:.2f} but only {gross:.2f} was charged",
                               "detail": "More money left than came in - check the refund was not keyed or processed twice."})

    # Statistical outliers on log(amount) using median absolute deviation.
    amounts = [(c, x) for c, x in amounts if x and x > 0 and not c.gifts[0].bad]  # an unreadable or zero amount is invalid data, not an outlier
    vals = [math.log(x) for _, x in amounts]
    if len(vals) >= 30:
        med = median(vals)
        mad = median(abs(v - med) for v in vals) or 1e-9
        for (c, cad), v in zip(amounts, vals):
            z = 0.6745 * (v - med) / mad
            if abs(z) >= a["robust_z"]:
                out[c.key].append({"code": "amount_outlier", "severity": "medium",
                                   "label": f"Unusual amount for this period (robust z = {z:.1f})",
                                   "detail": "Far from typical gift sizes. Could be a keying error (extra zero) or a genuine major gift."})
    return out


def _by_donor_day(pay, a):
    g = defaultdict(list)
    for c in pay:
        x = c.gifts[0]
        if x.amount > a["card_testing_max_amount"] and x.donor:
            g[(x.donor, x.date)].append(c)
    return g
