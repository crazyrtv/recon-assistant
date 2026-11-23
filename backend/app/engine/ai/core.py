"""AI assist - used only where the rule engine runs out of road.

Where it is used:
  * AMBIGUOUS cases: several records fit and the rules cannot choose (e.g. a bank
    narrative says "BILL THOMPSON" and two donors are William and Wilma Thompson).
  * UNIDENTIFIED_DEPOSIT / AMOUNT_MISMATCH / DEPOSIT_VARIANCE: suggest a likely
    explanation and what the reviewer should check.
  * Turning a reviewer's free-text reason into a structured rule proposal when no
    statistical learner recognises the pattern.

Guard rails:
  * Suggestions are advisory: never auto-applied, confidence capped (params.ai.max_confidence),
    always labelled as AI in the UI and the audit trail.
  * Data minimisation: only the case's own records are sent - no card data, no
    other donors, no account credentials.
  * Providers: 'offline' (deterministic heuristics, default, no network),
    'anthropic' (Claude API), 'bedrock' (Claude on Amazon Bedrock) or 'local' (an open-source
    model such as Llama served on your own machine by Ollama - no data leaves the building).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

from ..matcher import name_similarity
from ..statuses import STATUSES
from . import providers

NICKNAMES = {
    "BILL": "WILLIAM", "WILL": "WILLIAM", "LIZ": "ELIZABETH", "BETH": "ELIZABETH", "BOB": "ROBERT", "ROB": "ROBERT",
    "JIM": "JAMES", "JIMMY": "JAMES", "KATE": "KATHERINE", "KATIE": "KATHERINE", "PEGGY": "MARGARET", "MEG": "MARGARET",
    "DICK": "RICHARD", "RICK": "RICHARD", "TONY": "ANTHONY", "SANDY": "ALEXANDRA", "ALEX": "ALEXANDER", "MIKE": "MICHAEL",
    "DAVE": "DAVID", "STEVE": "STEPHEN", "SUE": "SUSAN", "JEN": "JENNIFER", "CHRIS": "CHRISTOPHER", "TOM": "THOMAS",
    "NICK": "NICHOLAS", "ANDY": "ANDREW", "DAN": "DANIEL", "MATT": "MATTHEW", "PAT": "PATRICIA", "SAM": "SAMUEL",
}

SYSTEM_PROMPT = """You assist a charity finance reviewer reconciling donations across a donor system, a payment processor, the bank and the general ledger.
A deterministic rule engine has already checked references, fees, settlement timing, refunds, FX and GL postings, and could not settle this case on its own.
Use only the evidence provided. Prefer the explanation that accounts for every amount and date. If the evidence does not support a choice, say so and return an empty suggested_candidate.
Your answer is a suggestion for a person; they make the decision.
Be crisp: the hypothesis is one plain sentence (at most 25 words) naming the likely cause and the amounts involved.
Give at most 3 reasoning points and at most 3 checks, each under 15 words, each pointing at a specific record, amount or date. No filler."""

ADVICE_SCHEMA = {
    "type": "object",
    "properties": {
        "hypothesis": {"type": "string", "description": "One-sentence most likely explanation."},
        "suggested_status": {"type": "string", "enum": list(STATUSES)},
        "suggested_candidate": {"type": "string", "description": "uid of the best candidate record, or empty string if none."},
        "confidence": {"type": "number", "description": "0 to 1."},
        "reasoning": {"type": "array", "items": {"type": "string"}},
        "checks_for_reviewer": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["hypothesis", "suggested_status", "suggested_candidate", "confidence", "reasoning", "checks_for_reviewer"],
    "additionalProperties": False,
}

RULE_SCHEMA = {
    "type": "object",
    "properties": {
        "applicable": {"type": "boolean"},
        "title": {"type": "string"},
        "explanation": {"type": "string"},
        "patch_json": {"type": "string", "description": "JSON object patch over the parameters, or '{}' when not applicable."},
    },
    "required": ["applicable", "title", "explanation", "patch_json"],
    "additionalProperties": False,
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _expand(name: str) -> str:
    return " ".join(NICKNAMES.get(t, t) for t in re.findall(r"[A-Z]+", (name or "").upper()))


def _minimal_case(case: dict, records: list[dict], candidates: list[dict]) -> dict:
    keep = ("uid", "source", "id", "date", "currency", "ref", "amount", "gross", "fee", "net", "type", "processor",
            "description", "account", "donor", "channel", "payout")
    return {
        "status_from_rules": case["status"], "status_meaning": STATUSES[case["status"]]["meaning"],
        "checklist_from_rules": [g["text"] for g in case.get("guidance") or []],
        "explanation_from_rules": case["explanation"],
        "failed_checks": [{"check": c["label"], "result": c["result"], "detail": c["detail"]} for c in case["checks"] if c["result"] in ("fail", "warn")],
        "records": [{k: r.get(k) for k in keep if r.get(k) not in (None, "")} for r in records],
        "candidates": [{"uid": c.get("uid"), "label": c.get("label"), "rule_score": c.get("score"), "why": c.get("why"),
                        **({k: c["record"].get(k) for k in keep if c.get("record") and c["record"].get(k) not in (None, "")})} for c in candidates],
    }


# ------------------------------------------------------------------ offline heuristics

def _offline_advice(case: dict, records: list[dict], candidates: list[dict], params: dict) -> dict:
    st = case["status"]
    reasoning, checks = [], []
    sug_status, sug_uid, conf = st, "", 0.3
    hyp = "No confident explanation from the evidence."
    if st == "AMBIGUOUS" and candidates:
        me = next((r for r in records if r["source"] == "bank"), None)
        scored = []
        for c in candidates:
            rec = c.get("record") or {}
            if me:  # orphan deposit choosing between gifts
                s = name_similarity(_expand(me.get("description", "")), _expand(rec.get("donor", "")))
            else:   # gift choosing between deposits
                gift = next((r for r in records if r["source"] == "gift"), {})
                s = name_similarity(_expand(rec.get("description", "")), _expand(gift.get("donor", "")))
            scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        need = 0.0 if me else 0.75   # a gift with one candidate deposit must match it strongly on its own
        if scored and scored[0][0] > need and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.1):
            s, best = scored[0]
            sug_uid, conf = best.get("uid", ""), min(0.55, 0.3 + s / 2)
            sug_status = "MATCHED"
            hyp = f"Most likely {best.get('label')} - names agree once common nicknames are expanded."
            reasoning.append(f"Name match after nickname expansion: {s:.0%}; runner-up {scored[1][0]:.0%}." if len(scored) > 1 else f"Name match {s:.0%}.")
        else:
            hyp = "Candidates are indistinguishable on amount, date and name."
            reasoning.append("All candidates have the same amount and similar dates; names do not separate them.")
            checks.append("Ask the bank for the payer details on the deposit, or contact the donors.")
        checks.append("Confirm the donor name on the bank deposit detail before linking.")
    elif st == "UNIDENTIFIED_DEPOSIT":
        bank = next((r for r in records if r["source"] == "bank"), {})
        d = (bank.get("description") or "").upper()
        if "INTEREST" in d:
            hyp, sug_status, conf = "Looks like bank interest, not a donation.", "UNIDENTIFIED_DEPOSIT", 0.5
            checks.append("Post to interest income instead of donations.")
        elif any(w in d for w in ("GRANT", "FOUNDATION", "FDN", "TRUST")):
            hyp, conf = "Looks like a grant or foundation gift that has not been entered in the donor system.", 0.45
            checks.append("Check with Philanthropy for an expected grant and create the gift record.")
        elif "CANADAHELPS" in d or "STRIPE" in d or "PAYOUT" in d:
            hyp, conf = "Looks like a processor payout whose detail is missing from the processor export.", 0.45
            checks.append("Download the payout detail report from the processor for this date.")
        else:
            hyp = "No pattern recognised in the bank narrative."
            checks.append("Request the deposit detail from the bank.")
        reasoning.append(f"Bank narrative: '{bank.get('description') or '(none)'}'.")
    elif st == "AMOUNT_MISMATCH":
        hyp, conf = "The donor-system amount was probably keyed incorrectly; the processor amount is what was actually charged.", 0.5
        reasoning.append("Processor and bank agree with each other, so the gift record is the outlier.")
        checks.append("Correct the gift amount in the donor system before receipting.")
    elif st == "DEPOSIT_VARIANCE":
        hyp, conf = "The processor adjusted the payout (fee correction, reserve or rounding).", 0.35
        checks.append("Compare with the processor's payout detail for this deposit.")
    else:
        # The rules already understand this item; summarise the checklist they produced.
        g = case.get("guidance") or []
        facts = [x["text"] for x in g if x.get("kind") == "fact"]
        todo = [x["text"] for x in g if not x.get("done") and x.get("kind") != "fact"]
        hyp = facts[0] if facts else (todo[0] if todo else STATUSES[st]["meaning"])
        reasoning += facts[1:3]
        checks += todo[:5]
        conf = 0.5
    conf = min(conf, params["ai"]["max_confidence"])
    return {"provider": "offline", "model": "heuristics-v1", "hypothesis": hyp, "suggested_status": sug_status,
            "suggested_uid": sug_uid, "confidence": round(conf, 2), "reasoning": reasoning, "checks_for_reviewer": checks,
            "generated_at": _now()}


# ------------------------------------------------------------------ Claude

def _complete(params: dict, user_text: str, schema: dict) -> dict:
    prov = providers.get(params["ai"])
    if prov is None:
        raise providers.AIError("offline")
    providers.log.info("asking %s for a suggestion", prov.name)
    return prov.complete_json(SYSTEM_PROMPT, user_text, schema)


def advise(params: dict, case: dict, records: list[dict], candidates: list[dict]) -> dict:
    provider = providers.resolve(params["ai"]["provider"])
    if provider == "offline":
        return _offline_advice(case, records, candidates, params)
    payload = _minimal_case(case, records, candidates)
    text = ("Reconciliation case needing judgement. Evidence (JSON):\n" + json.dumps(payload, default=str, indent=1) +
            "\n\nReturn your assessment. suggested_candidate must be one of the candidate uids or empty.")
    try:
        out = _complete(params, text, ADVICE_SCHEMA)
    except Exception as e:  # never block a review because AI is unavailable
        providers.log.warning("AI provider %s unavailable, using built-in helper: %s", provider, e)
        fb = _offline_advice(case, records, candidates, params)
        fb["error"] = str(e)
        return fb
    valid = {c.get("uid") for c in candidates}
    sug = out.get("suggested_candidate") or ""
    return {"provider": provider, "model": out.get("model"), "hypothesis": out["hypothesis"], "suggested_status": out["suggested_status"],
            "suggested_uid": sug if sug in valid else "", "confidence": round(min(float(out["confidence"]), params["ai"]["max_confidence"]), 2),
            "reasoning": out["reasoning"], "checks_for_reviewer": out["checks_for_reviewer"], "generated_at": _now()}


def propose_rule(params: dict, reason: str, evidence: dict) -> dict | None:
    """Translate a reviewer's free-text reason into a parameter patch (validated by the caller)."""
    if providers.resolve(params["ai"]["provider"]) == "offline":
        return _offline_rule(params, reason, evidence)
    tunables = {k: params[k] for k in ("settlement", "fees", "fee_tolerance", "amount_tolerance", "fx", "routing", "matching")}
    text = ("A reviewer corrected a reconciliation suggestion and explained why. Decide whether the explanation states a general rule "
            "that should change one of these parameters. Only propose a change the reason clearly supports.\n\n"
            f"Reviewer reason: {reason}\n\nCase evidence: {json.dumps(evidence, default=str)[:6000]}\n\n"
            f"Current tunable parameters: {json.dumps(tunables)}\n\n"
            "patch_json must be a JSON object that deep-merges over the parameters (only the keys that change).")
    try:
        out = _complete(params, text, RULE_SCHEMA)
    except Exception:
        return _offline_rule(params, reason, evidence)
    if not out.get("applicable"):
        return None
    try:
        patch = json.loads(out["patch_json"])
    except json.JSONDecodeError:
        return None
    return {"title": out["title"], "description": out["explanation"], "patch": patch} if patch else None


def _offline_rule(params: dict, reason: str, evidence: dict) -> dict | None:
    t = (reason or "").lower()
    proc = (evidence.get("money") or {}).get("processor") or "default"
    m = re.search(r"(\d+)\s*(?:business\s*)?days?", t)
    if m and any(w in t for w in ("settle", "deposit", "arriv", "payout", "lag", "take")):
        days = int(m.group(1))
        return {"title": f"{proc} settles within {days} days", "description": f"From reviewer note: '{reason}'",
                "patch": {"settlement": {proc: {"max_lag_days": days}}}}
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", t)
    if m and "fee" in t:
        pct = float(m.group(1)) / 100
        alts = list(params["fees"].get(proc, params["fees"]["default"]).get("alternatives", []))
        return {"title": f"Accept {proc} fee tier {pct:.2%}", "description": f"From reviewer note: '{reason}'",
                "patch": {"fees": {proc: {"alternatives": alts + [{"pct": pct, "fixed": 0.0, "note": reason[:80]}]}}}}
    return None
