"""Rule-engine parameters.

Every tunable the rule engine uses lives here as data, so that:
  * finance staff can change behaviour without code changes,
  * every change is a versioned, approved ruleset (change control),
  * the learning loop can *propose* changes as small JSON patches.
"""
from __future__ import annotations

import copy
import json
from typing import Any

DEFAULT_PARAMS: dict[str, Any] = {
    "functional_currency": "CAD",
    # ---------------------------------------------------------------- references
    "reference": {
        # Applied after upper-casing and stripping non-alphanumerics.
        # The learning loop proposes new aliases from reviewer link corrections.
        "aliases": [],
        # Patterns used to pull a payment reference out of free-text bank descriptions.
        "extract_patterns": [r"\bPAY[- ]?\d{3,}\b", r"\bCHQ[- #]?\d{3,}\b", r"\bSTK[- #]?\d{3,}\b"],
        # Patterns that identify a processor payout / batch id in bank descriptions.
        "payout_patterns": [r"\bPO_[A-Z0-9]{4,}\b", r"\bCHD-\d{4}-\d{2}[A-Z]?\b", r"\bPADB-\d{4}\b"],
        # Max edit distance for "reference typo" matching (requires amount agreement too).
        "fuzzy_max_distance": 1,
    },
    # ---------------------------------------------------------------- settlement timing
    # normal_lag_days: settlement inside this is a plain match.
    # max_lag_days: settlement up to this is an expected timing difference.
    # beyond max_lag_days: still linked, but flagged as an unusual delay.
    "settlement": {
        "default": {"normal_lag_days": 1, "max_lag_days": 3},
        "Stripe": {"normal_lag_days": 2, "max_lag_days": 3},
        "CanadaHelps": {"normal_lag_days": 25, "max_lag_days": 40},
        "PAD": {"normal_lag_days": 2, "max_lag_days": 4},
        "Bank": {"normal_lag_days": 2, "max_lag_days": 5},
    },
    # ---------------------------------------------------------------- fees
    # expected fee = pct * gross + fixed ; tolerance = max(abs, rel * expected)
    "fees": {
        "Stripe": {"pct": 0.03, "fixed": 0.0},
        "CanadaHelps": {"pct": 0.04, "fixed": 0.0},
        "PAD": {"pct": 0.0, "fixed": 0.25},
        "default": {"pct": 0.03, "fixed": 0.0},
    },
    "fee_tolerance": {"abs": 0.02, "rel": 0.05},
    "amount_tolerance": 0.0,          # extra allowance in CAD; 0 = amounts must agree to the cent
    # ---------------------------------------------------------------- FX
    "fx": {
        "tolerance_pct": 0.015,          # implied vs documented rate
        "rate_lookback_days": 5,         # use nearest prior documented rate
        "require_review": True,          # True: even a conversion within tolerance goes to a person
        "reference_rates": {},           # {ccy: {rate, band_pct, from, valid_days}} - learned from approved decisions
        "gl_in_functional_currency": False,  # True: ledger lines must be in CAD; False: kept in the gift's currency (A1 convention)
        "trust_uploaded_approvals": True,    # FX evidence rows marked Approved are accepted as approval evidence
        "gl_currency_ok": {},            # {ccy: True} - currencies the ledger may be posted in directly (approved policy)
    },
    # ---------------------------------------------------------------- channels
    "channels": {
        "Fundraise Up": {"processor": "Stripe", "expects_processor": True, "receipted_by": "WaterAid"},
        "CanadaHelps": {"processor": "CanadaHelps", "expects_processor": True, "receipted_by": "CanadaHelps"},
        "PAD": {"processor": "PAD", "expects_processor": True, "receipted_by": "WaterAid"},
        "Cheque": {"processor": None, "expects_processor": False, "receipted_by": "WaterAid"},
        "E-transfer": {"processor": None, "expects_processor": False, "receipted_by": "WaterAid"},
        "Stock": {"processor": None, "expects_processor": False, "receipted_by": "WaterAid", "kind": "securities"},
    },
    # ---------------------------------------------------------------- GL
    "gl_accounts": {
        "revenue": ["Donation Revenue"],
        "fee": ["Processing Fees"],
        "refund": ["Donation Refunds"],
        "gain_loss": ["Gain/Loss on Sale of Securities", "Realized Gain/Loss on Securities"],
    },
    # ---------------------------------------------------------------- candidate matching
    "matching": {
        "amount_date_window_days": 6,
        "name_similarity_min": 0.55,
        "name_similarity_margin": 0.15,   # best must beat runner-up by this much
        "batch_max_items": 2000,
        # A batch deposit with a description must mention its processor.
        "batch_keywords": {"Stripe": ["STRIPE"], "CanadaHelps": ["CANADAHELPS", "CANADA HELPS"], "PAD": ["PAD"]},
    },
    # ---------------------------------------------------------------- routing / human-in-the-loop
    "routing": {
        # Every match at or above this CAD value needs individual sign-off.
        "signoff_threshold": 500.0,
        # Low-value matches at or above this confidence may be approved in bulk
        # (still by a person, still logged per item).
        "bulk_min_confidence": 0.90,
        "bulk_statuses": ["MATCHED", "MATCHED_TIMING"],
    },
    # ---------------------------------------------------------------- status priority (first applicable wins)
    "status_priority": [
        "INVALID_DATA", "DUPLICATE", "DOUBLE_CHARGE", "MISSING_DONATION", "MISSING_PROCESSOR", "STOCK_PENDING_SALE",
        "AMOUNT_MISMATCH", "AMBIGUOUS", "MISSING_DEPOSIT", "IN_TRANSIT", "CHARGEBACK",
        "PAD_RETURN", "REFUND", "FX", "FEE_ANOMALY", "DEPOSIT_VARIANCE",
        "PAYOUT_VARIANCE", "UNIDENTIFIED_DEPOSIT", "GL_ISSUE", "UNUSUAL",
        "MATCHED_TIMING", "MATCHED",
    ],
    # Rule reliability priors (probability the rule's suggestion is right before any
    # reviewer feedback). Calibrated by reviewer decisions.
    "status_prior": {
        "MATCHED": 0.98, "MATCHED_TIMING": 0.95, "DUPLICATE": 0.93, "DOUBLE_CHARGE": 0.75,
        "MISSING_DONATION": 0.92, "MISSING_PROCESSOR": 0.85, "AMOUNT_MISMATCH": 0.85,
        "AMBIGUOUS": 0.50, "MISSING_DEPOSIT": 0.90, "IN_TRANSIT": 0.96, "CHARGEBACK": 0.95,
        "PAD_RETURN": 0.95, "REFUND": 0.94, "FX": 0.90, "FEE_ANOMALY": 0.88,
        "DEPOSIT_VARIANCE": 0.85, "PAYOUT_VARIANCE": 0.85, "UNIDENTIFIED_DEPOSIT": 0.85,
        "GL_ISSUE": 0.88, "UNUSUAL": 0.70,
    },
    # ---------------------------------------------------------------- anomaly / fraud signals
    "duplicates": {
        "ignore_repeated_rows": {},      # {source: True} - learned: that export repeats identical rows; count once, don't flag
    },
    "anomaly": {
        "card_testing_max_amount": 5.0,
        "card_testing_min_count": 3,
        "large_gift_cad": 5000.0,
        "quick_refund_days": 7,
        "quick_refund_min_cad": 1000.0,
        "robust_z": 6.0,
        "double_charge_window_days": 0,
    },
    # ---------------------------------------------------------------- learning loop
    "learning": {
        "calibration_enabled": True,
        "prior_strength": 20,          # pseudo-observations behind each prior
        # Matching "teach" decisions needed before a rule change is proposed. 1 = propose straight away;
        # still safe because every proposal is back-tested and needs a manager's approval.
        "min_support": 1,
        "min_support_alias": 1,
        "fx_band_pct": 0.03,             # learned FX reference rate: accept conversions within +/- this
        "fx_valid_days": 45,             # ...for this many days either side of the approved example
        "max_lag_cap_days": 10,
        "fx_tolerance_cap": 0.05,
        "amount_tolerance_cap": 1.00,
    },
    # ---------------------------------------------------------------- AI assist
    "ai": {
        "provider": "auto",           # auto | offline | claude_session | anthropic | bedrock | local | openai_compatible
        "session_model": "sonnet",    # model used through the local Claude session
        "local_url": "http://localhost:11434",   # Ollama (or any server speaking its /api/chat)
        "local_model": "llama3.1:8b",
        "model": "claude-opus-5-5",
        "bedrock_region": "us-east-1",
        "auto_statuses": ["AMBIGUOUS", "UNIDENTIFIED_DEPOSIT", "AMOUNT_MISMATCH", "DEPOSIT_VARIANCE"],
        "max_auto_cases": 40,
        "max_confidence": 0.60,       # AI-only suggestions never look certain
    },
}


ADDITIVE_LISTS = {"alternatives", "aliases"}  # learned items: a proposal adds to these, never wipes items approved since it was made


EPS = 0.0049  # below half a cent: floating-point noise, never a real difference


def money_tol(P: dict) -> float:
    return (P.get("amount_tolerance") or 0.0) + EPS


def apply_patch(base: dict, patch: dict) -> dict:
    """Apply a rule-change proposal: like deep_merge, but learned lists are unioned (order kept, duplicates dropped)."""
    import json as _json
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = apply_patch(out[k], v)
        elif k in ADDITIVE_LISTS and isinstance(v, list) and isinstance(out.get(k), list):
            seen = {_json.dumps(x, sort_keys=True) for x in out[k]}
            out[k] = out[k] + [x for x in v if _json.dumps(x, sort_keys=True) not in seen]
        else:
            out[k] = v
    return out


def deep_merge(base: dict, patch: dict) -> dict:
    """Return base updated with patch (dicts merged recursively, everything else replaced)."""
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def diff_params(old: Any, new: Any, path: str = "") -> list[dict]:
    """Flat list of {path, old, new} for display in the rule-change screen."""
    changes: list[dict] = []
    if isinstance(old, dict) and isinstance(new, dict):
        for k in sorted(set(old) | set(new)):
            changes += diff_params(old.get(k), new.get(k), f"{path}.{k}" if path else k)
    elif old != new:
        changes.append({"path": path, "old": old, "new": new})
    return changes


def settlement_for(params: dict, processor: str | None) -> dict:
    s = params["settlement"]
    return s.get(processor or "", s["default"])


def fee_profile(params: dict, processor: str | None) -> dict:
    f = params["fees"]
    return f.get(processor or "", f["default"])


def canonical(params: dict) -> str:
    return json.dumps(params, sort_keys=True)
