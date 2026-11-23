"""The reinforcement loop: reviewer decisions -> calibrated confidence + rule proposals.

Two kinds of learning, with different controls:
  1. Calibration (automatic, transparent): every accept / correct / reject updates
     the reliability of the rule that made the suggestion (a Beta posterior shown
     on screen). It changes confidence, never statuses.
  2. Rule proposals (need approval): repeated, consistent corrections are turned
     into a small parameter patch (e.g. "Stripe settles up to 5 days"). A proposal
     is back-tested on current data and only takes effect when an approver signs
     it off, creating a new ruleset version.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict

from .. import db
from .params import apply_patch, deep_merge, diff_params
from .records import simple_ref
from .statuses import MATCHED_STATUSES, STATUSES

def _n(n: int, word: str, plural: str | None = None) -> str:
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def _who(items) -> str:
    return "A reviewer" if len(items) == 1 else "Reviewers"


def _days(ds: list[int]) -> str:
    return (", ".join(map(str, ds[:-1])) + " and " if len(ds) > 1 else "") + f"{ds[-1]} day{'' if ds == [1] else 's'}"


ALLOWED_PATCH_ROOTS = {"settlement", "fees", "fee_tolerance", "amount_tolerance", "fx", "reference", "routing", "matching", "anomaly", "learning", "channels", "duplicates"}


def record_review(conn, case: dict, action: str, final_status: str | None, reason: str, reviewer: str, role: str,
                  teach: bool, link_changes: list[dict], review_seconds: float | None, basis: str, evidence: dict) -> int:
    if action not in ("accept", "correct", "reject"):
        raise ValueError("action must be accept, correct or reject")
    if action == "correct" and not (final_status or link_changes):
        raise ValueError("a correction needs a new status or a link change")
    if not (reason or "").strip():  # a reason is optional; the audit trail still says what was decided
        reason = {"accept": "Confirmed", "correct": "Corrected", "reject": "Sent back for investigation"}[action]
    final = case["status"] if action == "accept" else (final_status or case["status"]) if action == "correct" else None
    rid = conn.execute("""INSERT INTO review(at, run_id, case_id, case_key, fingerprint, action, original_status, final_status, reason, reviewer,
                          role, teach, basis, link_changes_json, review_seconds, evidence_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (db.now(), case["run_id"], case["id"], case["case_key"], case["fingerprint"], action, case["status"], final, reason,
                        reviewer, role, int(bool(teach)), basis, json.dumps(link_changes or []), review_seconds, json.dumps(evidence))).lastrowid
    state = {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[action]
    conn.execute("UPDATE recon_case SET review_state=?, final_status=?, reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
                 (state, final, reviewer, db.now(), reason, case["id"]))
    for lc in link_changes or []:
        conn.execute("INSERT INTO link_memory(uid, case_key, action, created_by, created_at, review_id, active) VALUES (?,?,?,?,?,?,1)",
                     (lc["uid"], lc.get("case_key") or case["case_key"], lc["action"], reviewer, db.now(), rid))
    col = {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[action]
    conn.execute(f"INSERT INTO rule_stat(status, {col}) VALUES (?, 1) ON CONFLICT(status) DO UPDATE SET {col} = rule_stat.{col} + 1", (case["status"],))
    h = db.audit(conn, reviewer, f"review.{action}", f"case:{case['case_key']}",
                 {"run": case["run_id"], "review": rid, "from": case["status"], "to": final, "reason": reason, "basis": basis, "teach": bool(teach),
                  "links": link_changes, "confidence": case["confidence"], "fingerprint": case["fingerprint"]})
    conn.execute("UPDATE review SET audit_hash=? WHERE id=?", (h, rid))
    return rid


# ------------------------------------------------------------------ proposal generators

def _teach_reviews(conn) -> list[dict]:
    out = []
    for r in db.rows(conn, "SELECT * FROM review WHERE teach=1 AND action IN ('accept','correct') ORDER BY id"):
        r["evidence"] = json.loads(r["evidence_json"] or "{}")
        r["link_changes"] = json.loads(r["link_changes_json"] or "[]")
        out.append(r)
    return out


def _approved_matched(r) -> bool:
    return (r["final_status"] or r["original_status"]) in MATCHED_STATUSES


def gen_lag(params, reviews) -> list[dict]:
    by_proc = defaultdict(list)
    for r in reviews:
        if not _approved_matched(r):
            continue
        for f in r["evidence"].get("flags", []):
            if f.get("code") == "unusual_lag" and f.get("value") is not None:
                by_proc[r["evidence"].get("money", {}).get("processor") or "default"].append((f["value"], r))
    out = []
    L = params["learning"]
    for proc, vals in by_proc.items():
        if len(vals) < L["min_support"]:
            continue
        cur = params["settlement"].get(proc, params["settlement"]["default"])
        new = min(max(v for v, _ in vals), L["max_lag_cap_days"])
        if new <= cur["max_lag_days"]:
            continue
        out.append({"kind": "settlement_window", "signature": f"lag:{proc}:{new}",
                    "title": f"Allow {proc} settlements up to {new} days",
                    "description": f"{_who(vals)} approved {_n(len(vals), f'{proc} item')} that settled in {_days(sorted({v for v, _ in vals}))}, "
                                   f"above the current {cur['max_lag_days']}-day limit, as normal timing differences.",
                    "patch": {"settlement": {proc: {"max_lag_days": new}}},
                    "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": v, "by": r["reviewer"], "reason": r["reason"]} for v, r in vals]})
    return out


def gen_fee(params, reviews) -> list[dict]:
    samples = defaultdict(list)
    for r in reviews:
        if r["original_status"] != "FEE_ANOMALY" or not _approved_matched(r):
            continue
        for ch in r["evidence"].get("checks", []):
            if ch["id"].startswith("fee:") and ch["result"] == "fail" and ch.get("data"):
                d = ch["data"]
                samples[d["processor"]].append((d["gross"], d["fee"], r))
    out = []
    for proc, ss in samples.items():
        if len(ss) < params["learning"]["min_support"]:
            continue
        rates = [f / g for g, f, _ in ss if g]
        pct = round(sum(rates) / len(rates), 4)
        spread = max(rates) - min(rates)
        if spread > 0.002:
            # try pct + fixed by least squares
            n = len(ss)
            sx = sum(g for g, _, _ in ss); sy = sum(f for _, f, _ in ss)
            sxx = sum(g * g for g, _, _ in ss); sxy = sum(g * f for g, f, _ in ss)
            den = n * sxx - sx * sx
            if not den:
                continue
            a = (n * sxy - sx * sy) / den
            b = (sy - a * sx) / n
            resid = max(abs(f - (a * g + b)) for g, f, _ in ss)
            if resid > 0.03:
                continue
            tier = {"pct": round(a, 4), "fixed": round(b, 2)}
        else:
            tier = {"pct": pct, "fixed": 0.0}
        prof = params["fees"].get(proc, params["fees"]["default"])
        alts = list(prof.get("alternatives", []))
        if any(abs(t["pct"] - tier["pct"]) < 1e-4 and abs(t["fixed"] - tier["fixed"]) < 0.005 for t in alts):
            continue
        tier["note"] = "learned from reviewer approvals"
        out.append({"kind": "fee_tier", "signature": f"fee:{proc}:{tier['pct']}:{tier['fixed']}",
                    "title": f"Accept {proc} fee tier {tier['pct']:.2%}" + (f" + ${tier['fixed']:.2f}" if tier["fixed"] else ""),
                    "description": f"{_who(ss)} approved {_n(len(ss), f'{proc} charge')} with a fee of {min(rates):.2%}" + (f"-{max(rates):.2%}" if max(rates) - min(rates) > 1e-6 else "") + " "
                                   f"(schedule {prof['pct']:.2%}). Add this as an approved alternative tier.",
                    "patch": {"fees": {proc: {"alternatives": alts + [tier]}}},
                    "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": f"{f:.2f} on {g:.2f}", "by": r["reviewer"], "reason": r["reason"]} for g, f, r in ss]})
    return out


def _alias_rule(src: str, dst: str):
    m1 = re.fullmatch(r"([A-Z]*?)0*(\d+)([A-Z]*)", src)
    m2 = re.fullmatch(r"([A-Z]*?)0*(\d+)", dst)
    if not (m1 and m2) or int(m1.group(2)) != int(m2.group(2)) or m1.group(1) == m2.group(1) and not m1.group(3):
        return None
    return {"pattern": f"^{m1.group(1)}0*(\\d+){m1.group(3)}$", "replace": f"{m2.group(1)}\\1"}


def gen_alias(params, reviews) -> list[dict]:
    support = defaultdict(list)
    for r in reviews:
        ref = r["evidence"].get("ref")
        if not ref:
            continue
        for rec in r["evidence"].get("records", []):
            raw = simple_ref(rec.get("ref") or "")
            if raw and raw != ref:
                rule = _alias_rule(raw, ref)
                if rule:
                    support[(rule["pattern"], rule["replace"])].append((raw, ref, r))
    out = []
    existing = params["reference"].get("aliases", [])
    for (pat, rep), ss in support.items():
        if len({x[1] for x in ss}) < params["learning"]["min_support_alias"] or any(a["pattern"] == pat for a in existing):
            continue
        out.append({"kind": "reference_alias", "signature": f"alias:{pat}->{rep}",
                    "title": f"Treat references like {ss[0][0]} as {ss[0][1]}",
                    "description": f"{_who(ss)} confirmed {_n(len(ss), 'match', 'matches')} where one system wrote the reference as "
                                   f"{', '.join(sorted({x[0] for x in ss})[:3])} and another as {', '.join(sorted({x[1] for x in ss})[:3])}. "
                                   f"Rule: {pat} -> {rep}.",
                    "patch": {"reference": {"aliases": existing + [{"pattern": pat, "replace": rep, "note": "learned from reviewer approvals"}]}},
                    "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": f"{a} = {b}", "by": r["reviewer"], "reason": r["reason"]} for a, b, r in ss]})
    return out


def gen_tolerance(params, reviews) -> list[dict]:
    vals = []
    for r in reviews:
        if r["original_status"] != "DEPOSIT_VARIANCE" or not _approved_matched(r):
            continue
        m = r["evidence"].get("money", {})
        if m.get("deposit") is not None and m.get("expected") is not None:
            vals.append((abs(m["deposit"] - m["expected"]), r))
    L = params["learning"]
    if len(vals) < L["min_support"]:
        return []
    new = round(math.ceil(max(v for v, _ in vals) * 100) / 100, 2)
    if new <= params["amount_tolerance"] or new > L["amount_tolerance_cap"]:
        return []
    return [{"kind": "amount_tolerance", "signature": f"tol:{new}", "title": f"Treat differences up to ${new:.2f} as rounding",
             "description": f"{_who(vals)} approved {_n(len(vals), 'deposit')} that differed by at most ${new:.2f} as matched.",
             "patch": {"amount_tolerance": new},
             "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": f"{v:.2f}", "by": r["reviewer"], "reason": r["reason"]} for v, r in vals]}]


def gen_fx(params, reviews) -> list[dict]:
    """Approved foreign-currency items -> a reference rate per currency (and, if accepted, ledger postings in that currency)."""
    L, fx = params["learning"], params["fx"]
    samples = defaultdict(list)
    for r in reviews:
        if r["original_status"] != "FX" or (r["final_status"] or "FX") not in ("FX", *MATCHED_STATUSES):
            continue
        m = r["evidence"].get("money") or {}
        checks = {c["id"]: c for c in r["evidence"].get("checks", [])}
        fxc = checks.get("fx")
        if "payout_fx" in checks:
            continue  # payout-level FX evidence decides these; an approved-looking deposit must not become a rate rule
        if not m.get("fx_implied") or not m.get("currency") or (fxc and fxc["result"] == "fail" and fxc.get("expected")):
            continue  # only learn where there was no documented rate (a documented rate that disagrees is a real problem)
        gl_fail = checks.get("gl_currency", {}).get("result") == "fail"
        day = next((x["date"] for x in r["evidence"].get("records", []) if x.get("source") == "bank" and x.get("date")), None)
        to = m.get("deposit_currency") or params["functional_currency"]
        key = m["currency"] if to == params["functional_currency"] else f"{m['currency']}>{to}"
        samples[key].append((m["fx_implied"], day, gl_fail, r))
    out = []
    for key, ss in samples.items():
        ccy, to = (key.split(">") + [params["functional_currency"]])[:2]
        if len(ss) < L["min_support"]:
            continue
        rates = sorted(x[0] for x in ss)
        rate = round(rates[len(rates) // 2], 4)
        band = L.get("fx_band_pct", 0.03)
        if max(rates) / min(rates) - 1 > band:
            continue  # the approved examples disagree with each other - not a single rate
        gl = any(x[2] for x in ss) and not (fx.get("gl_currency_ok") or {}).get(ccy)
        cur = (fx.get("reference_rates") or {}).get(key)
        if cur and abs(cur["rate"] - rate) < 1e-4 and not gl and not fx.get("require_review", True):
            continue
        day = max((x[1] for x in ss if x[1]), default=None)
        patch = {"fx": {"reference_rates": {key: {"rate": rate, "band_pct": band, "from": day, "valid_days": L.get("fx_valid_days", 45)}},
                        "require_review": False}}
        if gl:
            patch["fx"]["gl_currency_ok"] = {ccy: True}  # a dict, so several approved currencies merge instead of replacing each other
        lo, hi = rate * (1 - band), rate * (1 + band)
        out.append({"kind": "fx_rate", "signature": f"fx:{key}:{rate}:{int(gl)}",
                    "title": f"Use {rate:.4f} as the {ccy} to {to} rate when no documented rate is on file" + (f", and accept ledger postings in {ccy}" if gl else ""),
                    "description": f"{_who(ss)} approved {_n(len(ss), f'{ccy} gift')} converted to {to} at {rate:.4f}. {ccy} gifts banked in {to} at {lo:.4f}-{hi:.4f} "
                                   f"(within {band:.0%}) and banked within {L.get('fx_valid_days', 45)} days of {day} will be matched like any other gift; "
                                   f"conversions outside that band - e.g. a rate applied the wrong way round - are still flagged for a person.",
                    "patch": patch,
                    "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": f"{v:.4f}", "by": r["reviewer"], "reason": r["reason"]} for v, _, _, r in ss]})
    return out


def gen_gl_summary(params, reviews) -> list[dict]:
    """'No ledger line for this gift' approved as normal -> that channel is posted to the ledger as a summary, not gift by gift."""
    by_ch = defaultdict(list)
    for r in reviews:
        if r["original_status"] != "GL_ISSUE" or (r["final_status"] or "GL_ISSUE") not in ("GL_ISSUE", *MATCHED_STATUSES):
            continue
        ch = (r["evidence"].get("money") or {}).get("channel")
        miss = any(c["id"] == "gl_revenue" and c["result"] == "fail" and "No journal entry" in (c.get("detail") or "") for c in r["evidence"].get("checks", []))
        if ch and miss and params["channels"].get(ch, {}).get("expects_gl", True):
            by_ch[ch].append(r)
    return [{"kind": "gl_summary", "signature": f"glsum:{ch}",
             "title": f"{ch} gifts are posted to the ledger as a summary - don't expect a line per gift",
             "description": f"{_who(rs)} approved {_n(len(rs), f'{ch} gift')} with no ledger line of its own as normal. "
                            f"{ch} gifts are then matched on the cash side alone; ledger totals still show on the visual report.",
             "patch": {"channels": {ch: {"expects_gl": False}}},
             "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": "", "by": r["reviewer"], "reason": r["reason"]} for r in rs]}
            for ch, rs in by_ch.items() if len(rs) >= params["learning"]["min_support"]]


DUP_SOURCE = {"gift": "donor system", "proc": "Stripe / processor", "bank": "bank", "gl": "ledger"}


def gen_duplicates(params, reviews) -> list[dict]:
    """A repeated identical row confirmed as harmless -> that export's identical repeats are counted once without a review.
    Only exact repeats (same ID, same values); a second, different gift record for one payment always stays with a person."""
    ok = (params.get("duplicates") or {}).get("ignore_repeated_rows") or {}
    by_src = defaultdict(list)
    for r in reviews:
        if r["original_status"] != "DUPLICATE" or (r["final_status"] or "DUPLICATE") not in ("DUPLICATE", *MATCHED_STATUSES):
            continue
        ev = r["evidence"]
        detail = next((c.get("detail") or "" for c in ev.get("checks", []) if c["id"] == "duplicates"), "")
        if "identical repeated row" not in detail or "second gift record" in detail:
            continue  # only exact repeats are learnable
        seen, srcs = set(), set()
        for x in ev.get("records", []):
            key = (x.get("source"), x.get("id"))
            if key in seen:
                srcs.add(x.get("source"))
            seen.add(key)
        srcs |= {x.get("source") for x in ev.get("records", []) if x.get("dup_kind") == "repeated_row"}
        for src in srcs:
            if src and not ok.get(src):
                by_src[src].append(r)
    return [{"kind": "duplicate_rows", "signature": f"dup:{src}",
             "title": f"The {DUP_SOURCE.get(src, src)} export repeats identical rows - count them once and don't flag",
             "description": f"{_who(rs)} confirmed {_n(len(rs), 'repeated row')} in the {DUP_SOURCE.get(src, src)} export as a harmless repeat. "
                            f"Identical repeats (same ID, same values) are then counted once without a review; a second, different record "
                            f"for the same payment is still flagged.",
             "patch": {"duplicates": {"ignore_repeated_rows": {src: True}}},
             "evidence": [{"review_id": r["id"], "case_key": r["case_key"], "value": "", "by": r["reviewer"], "reason": r["reason"]} for r in rs]}
            for src, rs in by_src.items() if len(rs) >= params["learning"]["min_support"]]


GENERATORS = [gen_lag, gen_fee, gen_alias, gen_tolerance, gen_fx, gen_gl_summary, gen_duplicates]


def validate_patch(patch: dict) -> None:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("patch must be a non-empty object")
    bad = set(patch) - ALLOWED_PATCH_ROOTS
    if bad:
        raise ValueError(f"patch touches settings that cannot be changed this way: {sorted(bad)}")
    for a in patch.get("reference", {}).get("aliases", []):
        re.compile(a["pattern"])


def upsert_proposal(conn, p: dict, source: str) -> int | None:
    validate_patch(p["patch"])
    ex = db.one(conn, "SELECT * FROM proposal WHERE signature=?", (p["signature"],))
    if ex:
        if ex["status"] == "open":
            conn.execute("UPDATE proposal SET support=?, evidence_json=?, description=?, patch_json=? WHERE id=?",
                         (len(p["evidence"]), json.dumps(p["evidence"]), p["description"], json.dumps(p["patch"]), ex["id"]))
        return ex["id"]
    same = db.one(conn, "SELECT * FROM proposal WHERE status='open' AND patch_json=?", (json.dumps(p["patch"]),))
    if same:  # another route (statistics vs. reviewer text) reached the same change: merge the evidence
        ev = json.loads(same["evidence_json"] or "[]")
        known = {e.get("review_id") for e in ev}
        ev += [e for e in p["evidence"] if e.get("review_id") not in known]
        conn.execute("UPDATE proposal SET support=?, evidence_json=? WHERE id=?", (len(ev), json.dumps(ev), same["id"]))
        return same["id"]
    pid = conn.execute("""INSERT INTO proposal(created_at, kind, title, description, patch_json, evidence_json, support, source, status, signature)
                          VALUES (?,?,?,?,?,?,?,?, 'open', ?)""",
                       (db.now(), p["kind"], p["title"], p["description"], json.dumps(p["patch"]), json.dumps(p["evidence"]),
                        len(p["evidence"]), source, p["signature"])).lastrowid
    db.audit(conn, "learner", "proposal.created", f"proposal:{pid}", {"title": p["title"], "patch": p["patch"], "source": source})
    return pid


def analyze(conn, params: dict) -> list[int]:
    reviews = _teach_reviews(conn)
    ids = []
    for gen in GENERATORS:
        for p in gen(params, reviews):
            pid = upsert_proposal(conn, p, "learner")
            if pid:
                ids.append(pid)
    conn.commit()
    return ids


def correction_patterns(conn) -> list[dict]:
    return db.rows(conn, """SELECT original_status, final_status, action, COUNT(*) n FROM review
                             GROUP BY original_status, final_status, action ORDER BY n DESC""")


def calibration(conn, params: dict) -> list[dict]:
    stats = {r["status"]: r for r in db.rows(conn, "SELECT * FROM rule_stat")}
    k = params["learning"]["prior_strength"]
    out = []
    for code, s in STATUSES.items():
        prior = params["status_prior"].get(code, 0.9)
        st = stats.get(code, {"accepted": 0, "corrected": 0, "rejected": 0})
        n = st["accepted"] + st["corrected"] + st["rejected"]
        post = (prior * k + st["accepted"]) / (k + n) if n else prior
        out.append({"status": code, "label": s["label"], "prior": prior, "posterior": round(post, 4), "accepted": st["accepted"],
                    "corrected": st["corrected"], "rejected": st["rejected"], "n": n})
    return out


def describe_patch(params: dict, patch: dict) -> list[dict]:
    return diff_params(params, apply_patch(params, patch))
