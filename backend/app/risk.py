"""Risk & fraud view: which signals fired, where, how much money, and the riskiest items first."""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from . import db

SIGNALS = {
    "card_testing": ("Card testing", "Many tiny gifts from one donor in a day - someone checking stolen cards.", "high"),
    "possible_double_charge": ("Possible double charge", "Same donor, amount and day under different payment references.", "high"),
    "quick_large_refund": ("Large gift refunded quickly", "Donate big, ask for a refund - a classic stolen-card pattern.", "high"),
    "over_refund": ("Refund larger than the gift", "More money left than came in.", "high"),
    "fx_rate_outlier": ("FX rate far from the documented rate", "Conversion well outside tolerance - check amount and currency.", "high"),
    "id_conflict": ("Same ID, different values", "A record was edited between exports.", "high"),
    "donor_velocity": ("Many gifts from one donor in a day", "Could be intended, a recurring-gift error, or abuse.", "medium"),
    "amount_outlier": ("Unusual amount", "Far from typical gift sizes - keying error or a genuine major gift.", "medium"),
    "large_gift": ("Large gift", "Always signed off individually.", "medium"),
    "large_unidentified": ("Large unexplained bank item", "Money in the bank nobody can explain.", "medium"),
    "gl_without_donor": ("Revenue without a donor", "Ledger revenue that cannot be receipted.", "medium"),
    "unusual_lag": ("Unusually slow settlement", "The money took longer than usual to arrive.", "medium"),
    "ref_mismatch": ("Reference typo", "Linked on amount and date; fix the reference.", "medium"),
    "batch_exclusion_guess": ("Look-alike items in a batch", "Totals are right; which item is outstanding needs a person.", "medium"),
}
WEIGHT = {"high": 3.0, "medium": 1.0, "low": 0.0}
# What a person should do about each pattern (shown on the Risk & fraud page).
TODO = {
    "card_testing": "Refund the tiny gifts, block the card in Stripe Radar, and do not issue receipts.",
    "possible_double_charge": "Ask the donor whether both gifts were intended; refund the second one if not.",
    "quick_large_refund": "Check the refund request came from the donor through a known channel and went back to the original card.",
    "over_refund": "Check the refund was not processed twice, and recover the extra amount.",
    "fx_rate_outlier": "Check the deposit amount and currency with the bank before matching.",
    "id_conflict": "Ask whoever exported the file which version is right; the record changed between exports.",
    "donor_velocity": "Confirm the gifts are intended - it may be a recurring-gift set-up error.",
    "amount_outlier": "Check for a typing error (an extra zero) - or thank a major donor.",
    "large_unidentified": "Find out who sent it (bank detail, Philanthropy) before it is counted as a donation.",
    "gl_without_donor": "Create the donor record before any receipt is issued.",
}
FRAUD = set(TODO)  # the Risk & fraud page shows these; timing and reference signals stay on the item only


def overview(conn) -> dict:
    r = db.one(conn, "SELECT id FROM run ORDER BY id DESC LIMIT 1")
    if not r:
        return {"signals": [], "items": [], "points": [], "daily": []}
    cases = db.rows(conn, "SELECT id, case_key, status, route, amount_cad, primary_date, donor, review_state, flags_json, money_json FROM recon_case WHERE run_id=?", (r["id"],))
    sig = defaultdict(lambda: {"count": 0, "amount_cad": 0.0, "pending": 0, "case_ids": []})
    items, points = [], []
    daily = defaultdict(lambda: {"gifts": 0, "flagged": 0, "refunds": 0, "refund_cad": 0.0})
    for c in cases:
        flags = [f for f in json.loads(c["flags_json"] or "[]") if f["code"] in FRAUD]
        m = json.loads(c["money_json"] or "{}")
        d = c["primary_date"]
        if d and m.get("gift") is not None:
            daily[d]["gifts"] += 1
        if d and m.get("refunds"):
            daily[d]["refunds"] += 1
            daily[d]["refund_cad"] += -(m["refunds"] or 0)
        if not flags:
            continue
        score = sum(WEIGHT.get(SIGNALS[f["code"]][2], 0) for f in flags) + (1 if c["route"] == "exception" else 0)
        for f in {f["code"] for f in flags}:
            s = sig[f]
            s["count"] += 1
            s["amount_cad"] += c["amount_cad"] or 0
            s["pending"] += c["review_state"] == "pending"
            if len(s["case_ids"]) < 5:
                s["case_ids"].append(c["id"])
        if d:
            daily[d]["flagged"] += 1
        top = max(flags, key=lambda f: WEIGHT.get(SIGNALS[f["code"]][2], 0))
        items.append({"case_id": c["id"], "item": c["case_key"], "donor": c["donor"], "amount_cad": c["amount_cad"], "date": d, "status": c["status"],
                      "review_state": c["review_state"], "score": score, "signals": [SIGNALS[f["code"]][0] for f in flags], "top": top["code"]})
        if d:
            points.append({"case_id": c["id"], "date": d, "amount_cad": max(0.5, c["amount_cad"] or 0.5), "code": top["code"], "severity": SIGNALS[top["code"]][2],
                           "label": SIGNALS[top["code"]][0], "item": c["case_key"]})
    items.sort(key=lambda x: (-x["score"], -(x["amount_cad"] or 0)))
    signals = [{"code": k, "label": SIGNALS[k][0], "explain": SIGNALS[k][1], "severity": SIGNALS[k][2], "todo": TODO.get(k, ""), **{kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()}}
               for k, v in sig.items()]
    signals.sort(key=lambda s: (-WEIGHT[s["severity"]], -s["count"]))
    total_gifts = sum(v["gifts"] for v in daily.values())
    return {"signals": signals, "items": items[:60], "points": points[:5000],
            "daily": [{"date": d, **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items()}} for d, x in sorted(daily.items())],
            "summary": {"flagged_items": len(items), "high": sum(1 for i in items if i["score"] >= 3), "pending": sum(1 for i in items if i["review_state"] == "pending"),
                        "flagged_cad": round(sum(i["amount_cad"] or 0 for i in items), 2), "gifts": total_gifts,
                        "refund_rate": round(sum(v["refunds"] for v in daily.values()) / total_gifts, 4) if total_gifts else 0}}
