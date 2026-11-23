"""Score engine suggestions against an answer key.

Measures both directions of error, as the brief asks:
  * incorrect matches - the key says exception, we said matched (accounting risk)
  * missed matches   - the key says matched, we raised an exception (extra review)
and the dollar effect of each.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from .. import db
from .statuses import MATCHED_STATUSES, STATUSES, code_for_key_label

EQUIV_NOTE = ("The sample answer key labels D1002 'Matched - Fee' and D1001 'Matched' although their data is identical "
              "(both 3% fee, 1-day settlement). Both map to Matched.")


def _nid(uid: str) -> str:
    return uid.split(":", 1)[1].rsplit("#", 1)[0]


def cases_from_run(conn, run_id: int) -> list[dict]:
    cases = db.rows(conn, "SELECT * FROM recon_case WHERE run_id=?", (run_id,))
    links = defaultdict(list)
    for l in db.rows(conn, "SELECT case_id, uid, source, role, method FROM case_link WHERE run_id=?", (run_id,)):
        links[l["case_id"]].append(l)
    for c in cases:
        c["links"] = links[c["id"]]
        c["ai"] = json.loads(c["ai_json"]) if c.get("ai_json") else None
    return cases


def evaluate(conn, cases: list[dict], use_final: bool = False) -> dict:
    key = db.rows(conn, "SELECT * FROM answer_key")
    if not key:
        return {"has_key": False}
    idx: dict[tuple, dict] = {}
    group_idx: dict[str, dict] = {}
    for c in cases:
        if c["case_key"].startswith(("PAYOUT:", "BATCH:")):
            for l in c["links"]:
                if l["source"] == "bank":
                    group_idx[_nid(l["uid"])] = c
        for l in c["links"]:
            if l["role"] == "duplicate":
                continue
            src = {"gift": "gift", "proc": "proc", "bank": "bank", "gl": "gl"}[l["source"]]
            k = (src, _nid(l["uid"]))
            # deposits shared by a batch belong to many cases; prefer the payment case
            if k not in idx or (src == "bank" and idx[k]["case_key"].startswith(("PAYOUT:", "BATCH:"))):
                idx[k] = c

    def split(s):
        return {x.strip() for x in (s or "").replace(";", ",").split(",") if x.strip()}

    rows, matched_cases = [], set()
    conf = defaultdict(Counter)
    scen = defaultdict(lambda: Counter())
    eff = Counter()
    for k in key:
        exp_code = code_for_key_label(k["status_code"]) or code_for_key_label(k["status"])
        exp_proc, exp_dep, exp_gl = split(k["expected_processor_ids"]), split(k["expected_deposit_ids"]), split(k["expected_gl_ids"])
        case = None
        if exp_code in ("PAYOUT_VARIANCE",) and not k["donation_id"]:
            case = next((group_idx[i] for i in sorted(exp_dep) if i in group_idx), None)
        if case is None and k["donation_id"]:
            case = idx.get(("gift", k["donation_id"]))
        for src, ids in (("proc", exp_proc), ("bank", exp_dep), ("gl", exp_gl)):
            if case is None:
                for i in sorted(ids):
                    case = idx.get((src, i))
                    if case:
                        break
        got = None
        if case:
            matched_cases.add(case["case_key"])
            got = (case.get("final_status") or case["status"]) if use_final else case["status"]
        got_proc = {_nid(l["uid"]) for l in (case or {}).get("links", []) if l["source"] == "proc" and l["role"] not in ("duplicate", "item")}
        got_dep = {_nid(l["uid"]) for l in (case or {}).get("links", []) if l["source"] == "bank" and l["role"] != "duplicate"}
        status_ok = got == exp_code
        proc_ok = not exp_proc or exp_proc <= got_proc
        dep_ok = exp_dep == got_dep if exp_dep or got_dep else True
        if exp_code == "AMBIGUOUS":
            dep_ok = True  # by definition no deposit is linked until a person chooses
        if "interchangeable" in (k["scenario"] or "").lower():
            dep_ok = bool(got_dep) and got_dep <= exp_dep  # identical items: either pairing is correct
        link_ok = proc_ok and dep_ok
        amt = (case or {}).get("amount_cad") or 0
        exp_matched = exp_code in MATCHED_STATUSES
        got_matched = got in MATCHED_STATUSES
        if exp_matched and not got_matched:
            eff["missed_match_n"] += 1
            eff["missed_match_cad"] += amt
        if not exp_matched and got_matched:
            eff["false_match_n"] += 1
            eff["false_match_cad"] += amt
        if not link_ok:
            eff["wrong_link_n"] += 1
            eff["wrong_link_cad"] += amt
        conf[exp_code or "?"][got or "NOT FOUND"] += 1
        scen[k["scenario"] or exp_code]["n"] += 1
        scen[k["scenario"] or exp_code]["ok"] += int(status_ok and link_ok)
        ai_ok = None
        if case and case.get("ai") and exp_dep:
            sug = case["ai"].get("suggested_uid") or ""
            ai_ok = bool(sug) and _nid(sug) in exp_dep | exp_proc or (case["ai"].get("suggested_key", "").endswith(tuple(exp_dep)))
        rows.append({"key_id": k["id"], "donation_id": k["donation_id"], "scenario": k["scenario"], "expected": exp_code,
                     "expected_label": k["status"], "got": got, "case_key": case["case_key"] if case else None,
                     "case_id": case.get("id") if case else None, "status_ok": status_ok, "link_ok": link_ok,
                     "expected_processor": sorted(exp_proc), "got_processor": sorted(got_proc),
                     "expected_deposit": sorted(exp_dep), "got_deposit": sorted(got_dep), "amount_cad": amt, "ai_ok": ai_ok,
                     "note": k["note"]})
    n = len(rows)
    exp_exc = [r for r in rows if r["expected"] not in MATCHED_STATUSES]
    flagged = [r for r in exp_exc if r["got"] and r["got"] not in MATCHED_STATUSES]
    ai_rows = [r for r in rows if r["ai_ok"] is not None]
    extra = Counter(c["status"] for c in cases if c["case_key"] not in matched_cases)
    return {
        "has_key": True, "n": n,
        "status_accuracy": round(sum(r["status_ok"] for r in rows) / n, 4) if n else None,
        "link_accuracy": round(sum(r["link_ok"] for r in rows) / n, 4) if n else None,
        "full_accuracy": round(sum(r["status_ok"] and r["link_ok"] for r in rows) / n, 4) if n else None,
        "exception_recall": round(len(flagged) / len(exp_exc), 4) if exp_exc else None,
        "exceptions_expected": len(exp_exc),
        "effects": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in eff.items()},
        "confusion": {k: dict(v) for k, v in conf.items()},
        "by_scenario": [{"scenario": s, "n": v["n"], "ok": v["ok"], "accuracy": round(v["ok"] / v["n"], 4)} for s, v in sorted(scen.items())],
        "ai": {"n": len(ai_rows), "correct": sum(1 for r in ai_rows if r["ai_ok"])},
        "cases_not_in_key": dict(extra),
        "mismatches": [r for r in rows if not (r["status_ok"] and r["link_ok"])],
        "rows": rows,
        "notes": [EQUIV_NOTE],
        "labels": {k: v["label"] for k, v in STATUSES.items()},
    }
