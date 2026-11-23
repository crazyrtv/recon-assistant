"""Application services used by the API (and the CLI / tests)."""
from __future__ import annotations

import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from . import db, logs
from .engine import ai, learner, reconcile

log = logs.get("service")
from .engine.evaluate import cases_from_run, evaluate
from .engine.params import apply_patch, deep_merge, diff_params
from .config import settings
from .engine.statuses import MATCHED_STATUSES, STATUSES

TEAM = [
    {"name": "Alex Rivera", "role": "reviewer", "title": "Finance Officer"},
    {"name": "Jordan Lee", "role": "reviewer", "title": "Philanthropy Coordinator"},
    {"name": "Priya Shah", "role": "reviewer", "title": "Finance Associate"},
    {"name": "Sam Patel", "role": "approver", "title": "Finance Manager"},
    {"name": "Taylor Chen", "role": "approver", "title": "Director of Finance"},
]
SOLO = settings().user_name
TEAM_MODE = settings().team_mode
# Single-user mode (default): one person reviews, approves rule changes and closes the month.
# Team mode (RECON_TEAM_MODE=1): reviewers and approvers, with separation of duties.
USERS = TEAM if TEAM_MODE else [{"name": SOLO, "role": "approver", "title": "Finance"}]
ROLE = {**{u["name"]: u["role"] for u in TEAM}, SOLO: "approver"}  # team names stay valid for older decisions and scripts
TABLE = {"gift": "donation", "proc": "processor_txn", "bank": "bank_txn", "gl": "gl_entry"}


class ConflictError(Exception):
    """Another user (or a scheduled run) changed the item first."""

ECONOMICS_DEFAULT = {
    "staff_hourly_cad": 45.0,
    "baseline_minutes_per_txn": 2.0,
    "baseline_minutes_per_exception": 20.0,
    "bulk_seconds_per_item": 5.0,
    "signoff_minutes_per_item": 1.0,
    "exception_minutes_per_item": 8.0,
    "setup_hours": 60.0,
    "setup_cash_cad": 0.0,
    "hosting_monthly_cad": 25.0,
    "maintenance_hours_month": 3.0,
    "ai_cost_per_call_cad": 0.04,
    "ai_call_share": 0.02,
    "volumes": [250, 500, 1000, 2000, 3000, 5000, 10000, 20000],
}


def params_with_overrides(conn) -> tuple[int, dict]:
    v, params = reconcile.active_ruleset(conn)
    ai_set = db.get_setting(conn, "ai")
    if ai_set:
        params = deep_merge(params, {"ai": ai_set})
    return v, params


# ------------------------------------------------------------------ records

def records_by_uid(conn, uids: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    by_src = defaultdict(list)
    for u in set(uids):
        by_src[u.split(":", 1)[0]].append(u)
    for src, us in by_src.items():
        t = TABLE.get(src)
        if not t:
            continue
        for i in range(0, len(us), 500):
            chunk = us[i:i + 500]
            q = f"SELECT t.*, s.file_name, s.sheet, s.row_number, s.raw_json, s.batch_id FROM {t} t JOIN source_row s ON s.id=t.source_row_id WHERE t.uid IN ({','.join('?' * len(chunk))})"
            for r in db.rows(conn, q, tuple(chunk)):
                r["source"] = src
                r["raw"] = json.loads(r.pop("raw_json"))
                out[r["uid"]] = r
    return out


def _brief(r: dict) -> dict:
    src = r["source"]
    b = {"uid": r["uid"], "source": src, "id": r["nid"], "date": r["date"], "currency": r["currency"], "ref": r.get("payment_ref"),
         "file": r["file_name"], "sheet": r["sheet"], "row": r["row_number"], "raw": r["raw"]}
    if src == "gift":
        b.update(amount=r["amount"], donor=r["donor"], channel=r["channel"])
    elif src == "proc":
        b.update(gross=r["gross"], fee=r["fee"], net=r["net"], type=r["type"], processor=r["processor"], payout=r["payout_id"], amount=r["gross"])
    elif src == "bank":
        b.update(amount=r["amount"], description=r["description"])
    else:
        b.update(amount=r["amount"], account=r["account"])
    return b


# ------------------------------------------------------------------ runs

def ai_hook_factory(conn):
    def hook(params, cases):
        if params["ai"]["provider"] not in ("offline", "auto"):
            return  # network providers run on demand from the review screen
        params = {**params, "ai": {**params["ai"], "provider": "offline"}}  # runs pre-fill with the free built-in helper; "Ask AI" uses the real model
        todo = [c for c in cases if c["status"] in params["ai"]["auto_statuses"]][: params["ai"]["max_auto_cases"]]
        uids = [l["uid"] for c in todo for l in c["links"]] + [x["uid"] for c in todo for x in c["candidates"] if x.get("uid")]
        recs = records_by_uid(conn, uids)
        for c in todo:
            records = [_brief(recs[l["uid"]]) for l in c["links"] if l["uid"] in recs]
            cands = [dict(x, record=_brief(recs[x["uid"]]) if x.get("uid") in recs else None) for x in c["candidates"]]
            c["ai"] = ai.advise(params, c, records, cands)
    return hook


def run(conn, actor: str, trigger: str = "manual") -> dict:
    v, params = params_with_overrides(conn)
    res = reconcile.run_and_store(conn, actor, ai_hook=ai_hook_factory(conn), trigger=trigger)
    # Every run (scheduled or manual) also turns past "Teach" decisions into rule proposals, so nothing taught is ever lost.
    # Proposals still change nothing until they are approved.
    res["proposals"] = learner.analyze(conn, params)
    res["applied"] = auto_apply(conn, res["proposals"], actor)
    return res


def latest_run_id(conn) -> int | None:
    r = reconcile.latest_run(conn)
    return r["id"] if r else None


# ------------------------------------------------------------------ cases

CASE_SORT = {"amount": "amount_cad", "confidence": "confidence", "date": "primary_date", "status": "status", "key": "case_key"}


def list_cases(conn, run_id: int, status=None, route=None, state=None, q=None, flag=None, category=None,
               sort="priority", order="desc", limit=100, offset=0, assignee=None) -> dict:
    where, args = ["run_id=?"], [run_id]
    if assignee == "unassigned":
        where.append("assignee IS NULL")
    elif assignee and assignee != "all":
        where.append("assignee = ?")
        args.append(assignee)
    route_at = None
    for col, val in (("status", status), ("route", route), ("review_state", state), ("category", category)):
        if val:
            vals = val.split(",")
            if col == "route":
                route_at = (len(where), len(args), len(vals))
            where.append(f"{col} IN ({','.join('?' * len(vals))})")
            args += vals
    if q:  # reference, donor, explanation, amount - or the ID of any record linked to the item
        cond, cargs = db.search_clause(q, ["case_key", "explanation", "donor", "ref"], ["amount", "amount_cad"],
                                       ["EXISTS (SELECT 1 FROM case_link x WHERE x.case_id = recon_case.id AND {norm} LIKE ?)"])
        where.append(cond)
        args += cargs
    if flag:
        where.append("flags_json LIKE ?")
        args.append(f'%"code": "{flag}"%')
    w = " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM recon_case WHERE {w}", args).fetchone()[0]
    if sort == "priority":
        # Problems first; within them, items that are only waiting for the bank (in transit, shares not sold) come last.
        ob = ("CASE route WHEN 'exception' THEN 0 WHEN 'signoff' THEN 1 ELSE 2 END, "
              "CASE WHEN status IN ('IN_TRANSIT','STOCK_PENDING_SALE') THEN 1 ELSE 0 END, "
              "CASE review_state WHEN 'pending' THEN 0 WHEN 'rejected' THEN 1 ELSE 2 END, amount_cad DESC")
    else:
        ob = f"{CASE_SORT.get(sort, 'amount_cad')} {'ASC' if order == 'asc' else 'DESC'}"
    items = db.rows(conn, f"""SELECT id, case_key, status, category, route, confidence, amount, currency, amount_cad, primary_date, ref, channel,
                               donor, link_method, review_state, final_status, reviewed_by, flags_json, explanation, ai_json IS NOT NULL AS has_ai,
                               assignee, first_seen, prev_status, band
                               FROM recon_case WHERE {w} ORDER BY {ob} LIMIT ? OFFSET ?""", tuple(args + [limit, offset]))
    for it in items:
        it["flags"] = [{"code": f["code"], "severity": f["severity"], "label": f["label"]} for f in json.loads(it.pop("flags_json") or "[]")]
        it["label"] = STATUSES[it["status"]]["label"]
        it["explanation"] = (it["explanation"] or "")[:220]
    fw, fa = list(where), list(args)
    if route_at:
        del fw[route_at[0]]
        del fa[route_at[1]:route_at[1] + route_at[2]]
    facets = {
        "status": dict(conn.execute("SELECT status, COUNT(*) FROM recon_case WHERE run_id=? GROUP BY status", (run_id,)).fetchall()),
        # Route tab counts follow every other filter (whose items, review state, search...) so "Mine" shows my numbers.
        "route": dict(conn.execute(f"SELECT route, COUNT(*) FROM recon_case WHERE {' AND '.join(fw)} GROUP BY route", fa).fetchall()),
        "review_state": dict(conn.execute("SELECT review_state, COUNT(*) FROM recon_case WHERE run_id=? GROUP BY review_state", (run_id,)).fetchall()),
        "assignee": dict(conn.execute("SELECT COALESCE(assignee, 'unassigned'), COUNT(*) FROM recon_case WHERE run_id=? AND review_state='pending' GROUP BY 1", (run_id,)).fetchall()),
    }
    return {"total": total, "items": items, "facets": facets}


def case_detail(conn, case_id: int) -> dict:
    c = db.one(conn, "SELECT * FROM recon_case WHERE id=?", (case_id,))
    if not c:
        raise KeyError(case_id)
    c["breakdown"] = json.loads(c.pop("confidence_json") or "[]")
    for k in ("flags", "checks", "candidates"):
        c[k] = json.loads(c.pop(f"{k}_json") or "[]")
    ai_raw = c.pop("ai_json")
    c["ai"] = json.loads(ai_raw) if ai_raw else None
    c["money"] = json.loads(c.pop("money_json") or "{}")
    c["guidance"] = json.loads(c.pop("guidance_json") or "[]")
    links = db.rows(conn, "SELECT uid, source, role, method, score, allocated FROM case_link WHERE case_id=?", (case_id,))
    cand_uids = [x["uid"] for x in c["candidates"] if x.get("uid")]
    recs = records_by_uid(conn, [l["uid"] for l in links] + cand_uids)
    for l in links:
        if l["uid"] in recs:
            l["record"] = _brief(recs[l["uid"]])
    c["links"] = links
    for x in c["candidates"]:
        if x.get("uid") in recs:
            x["record"] = _brief(recs[x["uid"]])
    # Other cases this deposit is shared with (batched payouts).
    bank_uids = [l["uid"] for l in links if l["source"] == "bank"]
    c["shared_with"] = db.rows(conn, f"""SELECT DISTINCT rc.id, rc.case_key, rc.status FROM case_link cl JOIN recon_case rc ON rc.id = cl.case_id
                                         WHERE cl.run_id=? AND cl.uid IN ({','.join('?' * len(bank_uids))}) AND rc.id != ? LIMIT 50""",
                                     tuple([c["run_id"]] + bank_uids + [case_id])) if bank_uids else []
    tl = []
    for l in links:
        r = l.get("record")
        if r and r["date"]:
            amt = r.get("net") if r["source"] == "proc" and l["role"] != "refund" else r.get("amount")
            tl.append({"date": r["date"], "source": r["source"], "role": l["role"], "id": r["id"], "amount": l.get("allocated") if l["role"] == "deposit_batch" else amt,
                       "currency": r["currency"]})
    c["timeline"] = sorted(tl, key=lambda x: (x["date"], ["gift", "proc", "bank", "gl"].index(x["source"])))
    c["history"] = db.rows(conn, "SELECT id, at, run_id, action, original_status, final_status, reason, reviewer, role, teach, basis, review_seconds, link_changes_json, fingerprint, audit_hash, evidence_json FROM review WHERE case_key=? ORDER BY id DESC", (c["case_key"],))
    for h in c["history"]:
        ev = json.loads(h.pop("evidence_json") or "{}")
        h["evidence"] = {"confidence": ev.get("confidence"), "records": len(ev.get("records", [])),
                         "passed": sum(1 for x in ev.get("checks", []) if x.get("result") == "pass"),
                         "open": [x["label"] for x in ev.get("checks", []) if x.get("result") in ("fail", "warn")]}
    c["lifecycle"] = db.rows(conn, """SELECT rc.run_id, r.started_at, r.trigger, rc.status, rc.route, rc.review_state, rc.confidence
                                      FROM recon_case rc JOIN run r ON r.id = rc.run_id WHERE rc.case_key=? ORDER BY rc.run_id""", (c["case_key"],))
    c["status_meta"] = STATUSES[c["status"]]
    c["run"] = db.one(conn, "SELECT id, ruleset_version, period_start, period_end, started_at FROM run WHERE id=?", (c["run_id"],))
    v, params = params_with_overrides(conn)
    c["signoff_threshold"] = params["routing"]["signoff_threshold"]
    c["is_latest_run"] = c["run_id"] == latest_run_id(conn)
    return c


def link_candidates(conn, case_id: int, q: str | None = None) -> list[dict]:
    """Records a reviewer may attach to this case: unmatched bank / processor / gift records, nearest amounts first."""
    c = case_detail(conn, case_id)
    run_id = c["run_id"]
    target = abs(c["amount"] or 0)
    orphan_uids = [r["uid"] for r in db.rows(conn, """SELECT cl.uid FROM case_link cl JOIN recon_case rc ON rc.id=cl.case_id
        WHERE cl.run_id=? AND rc.status IN ('UNIDENTIFIED_DEPOSIT','AMBIGUOUS','MISSING_DONATION','MISSING_PROCESSOR','MISSING_DEPOSIT','GL_ISSUE')
        AND rc.id != ? AND cl.role != 'duplicate'""", (run_id, case_id))]
    recs = records_by_uid(conn, orphan_uids)
    out = []
    for r in recs.values():
        b = _brief(r)
        if q and q.lower() not in json.dumps(b).lower():
            continue
        amt = abs(b.get("amount") or 0)
        b["distance"] = round(abs(amt - target), 2)
        out.append(b)
    out.sort(key=lambda x: (x["distance"], x["date"] or ""))
    return out[:30]


def _evidence(conn, c: dict) -> dict:
    links = db.rows(conn, "SELECT uid FROM case_link WHERE case_id=?", (c["id"],))
    recs = records_by_uid(conn, [l["uid"] for l in links])
    return {"status": c["status"], "confidence": c["confidence"], "ref": c["ref"], "flags": json.loads(c["flags_json"] or "[]"),
            "checks": json.loads(c["checks_json"] or "[]"), "money": json.loads(c["money_json"] or "{}"),
            "records": [{k: v for k, v in _brief(r).items() if k != "raw"} for r in recs.values()]}


def review(conn, case_id: int, body: dict) -> dict:
    c = db.one(conn, "SELECT * FROM recon_case WHERE id=?", (case_id,))
    if not c:
        raise KeyError(case_id)
    latest = latest_run_id(conn)
    if c["run_id"] != latest:
        # A scheduled run happened while the reviewer had this open. If the evidence is the same,
        # the decision applies to the same item in the latest run; otherwise ask them to look again.
        same = db.one(conn, "SELECT * FROM recon_case WHERE run_id=? AND case_key=?", (latest, c["case_key"]))
        if not same or same["fingerprint"] != c["fingerprint"]:
            raise ConflictError("The data changed while you were reviewing (a new run found different records). Please reopen the item.")
        c = same
    from .closing import closed
    lock = closed(conn, c["primary_date"])
    if lock:
        raise ConflictError(f"{lock['period']} was closed by {lock['closed_by']} on {lock['closed_at'][:10]}. A manager must reopen the month before decisions change.")
    seen = body.get("seen_reviewed_at")
    if "seen_reviewed_at" in body and (c["reviewed_at"] or None) != (seen or None):
        raise ConflictError(f"{c['reviewed_by'] or 'Someone'} recorded a decision on this item at {(c['reviewed_at'] or '')[:16].replace('T', ' ')} "
                            "while you had it open. Refresh to see it before deciding.")
    reviewer = body.get("reviewer") or ""
    if reviewer not in ROLE:
        raise ValueError("Choose a reviewer")
    v, params = params_with_overrides(conn)
    if c["route"] != "bulk" and body.get("basis") == "bulk":
        raise ValueError("Only low-value, high-confidence matches can be approved in bulk")
    final = body.get("final_status")
    if final and final not in STATUSES:
        raise ValueError("Unknown status")
    evidence = _evidence(conn, c)
    log.info("decision on %s: %s -> %s by %s (%s)%s", c["case_key"], body["action"], final or c["status"], reviewer, body.get("basis") or "individual",
             " +teach" if body.get("teach") else "")
    rid = learner.record_review(conn, c, body["action"], final, body.get("reason", ""), reviewer, ROLE[reviewer],
                                bool(body.get("teach")), body.get("link_changes") or [], body.get("review_seconds"),
                                body.get("basis") or "individual", evidence)
    created = []
    if body.get("teach"):
        created = learner.analyze(conn, params)
        if not created and body.get("reason"):
            try:
                p = ai.propose_rule(params, body["reason"], evidence)
                if p:
                    learner.validate_patch(p["patch"])
                    sig = "ai:" + json.dumps(p["patch"], sort_keys=True)
                    pid = learner.upsert_proposal(conn, {**p, "kind": "ai_rule", "signature": sig,
                                                         "evidence": [{"review_id": rid, "case_key": c["case_key"], "value": "", "by": reviewer, "reason": body["reason"]}]},
                                                  "ai" if ai.providers.resolve(params["ai"]["provider"]) != "offline" else "text")
                    if pid:
                        created.append(pid)
            except (ValueError, KeyError):
                pass
    conn.execute("DELETE FROM viewer WHERE case_key=?", (c["case_key"],))
    conn.commit()
    applied = auto_apply(conn, created, reviewer)
    note = teach_note(c, params) if body.get("teach") and not created else None
    return {"review_id": rid, "proposals": created, "applied": applied, "teach_note": note,
            "needs_rerun": bool(body.get("link_changes")), "case_id": c["id"]}


def teach_note(c: dict, params: dict) -> str:
    """Why ticking Teach did not produce a rule - so the person is never left wondering why nothing changed."""
    checks = {ch["id"]: ch for ch in (c.get("checks") or json.loads(c.get("checks_json") or "[]"))}
    fx = checks.get("payout_fx")
    if fx and fx.get("result") == "fail":
        return ("Nothing was learned: this conversion is checked against the FX evidence file (" + fx.get("detail", "") + "). "
                "A decision cannot approve a rate - correct or approve the rate in the FX rates sheet and run again; every payout using it updates then.")
    if c["status"] in MATCHED_STATUSES:
        return "Nothing new to learn: the rules already match this item. Your decision is recorded."
    if c["status"] == "DUPLICATE":
        return ("Nothing was learned: this is a second, different record for the same payment (not an identical repeated row). "
                "That can mean two tax receipts, so it always stays with a person. Your decision is recorded.")
    if c["status"] == "FX":
        return "Nothing was learned: the conversion rate could not be worked out from this item (no deposit amount to compare)."
    return ("Nothing was learned from this one - confirming it as " + STATUSES[c["status"]]["label"] +
            " does not describe a pattern the rules can reuse (fees, settlement days, reference formats, rounding and FX rates can be taught). Your decision is recorded.")


def auto_apply(conn, pids: list[int], by: str) -> list[str]:
    """Single-user mode: a learned or edited rule takes effect straight away (re-checking everything), still versioned and
    undoable on Rules & learning -> History. Team mode keeps the back-test + manager approval step."""
    if TEAM_MODE:
        return []
    done = []
    for pid in dict.fromkeys(pids):
        p = db.one(conn, "SELECT id, title, status FROM proposal WHERE id=?", (pid,))
        if p and p["status"] == "open":
            decide(conn, pid, "approve", by if by in ROLE else SOLO, "Applied straight away (single-user mode) - undo on Rules & learning")
            done.append(p["title"])
    return done


def bulk_accept(conn, ids: list[int], reviewer: str, reason: str) -> dict:
    n, skipped = 0, []
    for i in ids:
        c = db.one(conn, "SELECT id, route, review_state FROM recon_case WHERE id=?", (i,))
        if not c or c["route"] != "bulk" or c["review_state"] != "pending":
            skipped.append(i)
            continue
        review(conn, i, {"action": "accept", "reviewer": reviewer, "reason": reason or "Bulk approval of low-value, high-confidence matches",
                         "basis": "bulk"})
        n += 1
    return {"accepted": n, "skipped": skipped}


def ask_ai(conn, case_id: int) -> dict:
    c = case_detail(conn, case_id)
    v, params = params_with_overrides(conn)
    records = [l["record"] for l in c["links"] if l.get("record")]
    adv = ai.advise(params, {"status": c["status"], "explanation": c["explanation"], "checks": c["checks"], "guidance": c["guidance"]},
                    records, c["candidates"])
    conn.execute("UPDATE recon_case SET ai_json=? WHERE id=?", (json.dumps(adv), case_id))
    db.audit(conn, "ai", "ai.advice", f"case:{c['case_key']}", {"provider": adv["provider"], "model": adv.get("model"),
                                                                "suggested_status": adv["suggested_status"], "suggested_uid": adv.get("suggested_uid")})
    conn.commit()
    return adv


# ------------------------------------------------------------------ rules

def rules_overview(conn) -> dict:
    v, params = params_with_overrides(conn)
    versions = db.rows(conn, "SELECT version, created_at, created_by, approved_by, parent, note, active, proposal_id, params_json FROM ruleset ORDER BY version DESC")
    by_v = {r["version"]: json.loads(r["params_json"]) for r in versions}
    for r in versions:
        p = by_v.get(r["parent"])
        r["changes"] = diff_params(p, by_v[r["version"]]) if p else []
        del r["params_json"]
    props = db.rows(conn, "SELECT * FROM proposal ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END, id DESC")
    for p in props:
        p["patch"] = json.loads(p.pop("patch_json"))
        p["evidence"] = json.loads(p.pop("evidence_json") or "[]")
        p["backtest"] = json.loads(p.pop("backtest_json") or "null")
        p["changes"] = diff_params(params, apply_patch(params, p["patch"]))
    return {"active_version": v, "params": params, "versions": versions, "proposals": props,
            "calibration": learner.calibration(conn, params), "patterns": learner.correction_patterns(conn)}


def create_manual_proposal(conn, patch: dict, title: str, description: str, by: str) -> int:
    learner.validate_patch(patch)
    sig = "manual:" + json.dumps(patch, sort_keys=True) + ":" + db.now()
    pid = learner.upsert_proposal(conn, {"kind": "manual", "signature": sig, "title": title or "Manual rule change",
                                         "description": description or "", "patch": patch,
                                         "evidence": [{"review_id": None, "case_key": None, "value": "", "by": by, "reason": description}]}, "manual")
    conn.execute("UPDATE proposal SET created_by=? WHERE id=?", (by, pid))
    conn.commit()
    auto_apply(conn, [pid], by)
    return pid


def backtest(conn, pid: int) -> dict:
    p = db.one(conn, "SELECT * FROM proposal WHERE id=?", (pid,))
    v, params = params_with_overrides(conn)
    new_params = apply_patch(params, json.loads(p["patch_json"]))
    base = reconcile.run_engine(conn, params)
    new = reconcile.run_engine(conn, new_params)
    b = {c["case_key"]: c for c in base["cases"]}
    n = {c["case_key"]: c for c in new["cases"]}
    changed = []
    for k in sorted(set(b) | set(n)):
        x, y = b.get(k), n.get(k)
        if not x or not y or x["status"] != y["status"] or x["route"] != y["route"]:
            changed.append({"case_key": k, "before": x and x["status"], "after": y and y["status"],
                            "route_before": x and x["route"], "route_after": y and y["route"],
                            "amount_cad": (y or x)["amount_cad"], "conf_before": x and x["confidence"], "conf_after": y and y["confidence"]})
    last = {r["case_key"]: r["final_status"] for r in db.rows(conn, """SELECT r.case_key, r.final_status FROM review r
             JOIN (SELECT case_key, MAX(id) mid FROM review GROUP BY case_key) m ON r.id = m.mid WHERE r.final_status IS NOT NULL""")}

    def agree(cs):
        hits = [cs[k]["status"] == f for k, f in last.items() if k in cs]
        return round(sum(hits) / len(hits), 4) if hits else None

    def summ(res):
        r = Counter(c["route"] for c in res["cases"])
        return {"exceptions": r["exception"], "signoff": r["signoff"], "bulk": r["bulk"]}

    ev_b, ev_n = evaluate(conn, base["cases"]), evaluate(conn, new["cases"])
    out = {"at": db.now(), "changed": len(changed), "changes": changed[:200], "before": summ(base), "after": summ(new),
           "reviewer_agreement_before": agree(b), "reviewer_agreement_after": agree(n),
           "accuracy_before": ev_b.get("full_accuracy"), "accuracy_after": ev_n.get("full_accuracy"),
           "exception_recall_before": ev_b.get("exception_recall"), "exception_recall_after": ev_n.get("exception_recall"),
           "bridge_unexplained_after": new["stats"]["bridge"]["unexplained"]}
    conn.execute("UPDATE proposal SET backtest_json=? WHERE id=?", (json.dumps(out), pid))
    conn.commit()
    return out


def decide(conn, pid: int, decision: str, by: str, note: str) -> dict:
    if ROLE.get(by) != "approver":
        raise PermissionError("Only a Finance Manager / Director (approver) can change the rules")
    p = db.one(conn, "SELECT * FROM proposal WHERE id=?", (pid,))
    if not p or p["status"] != "open":
        raise ValueError("Proposal is not open")
    if p.get("created_by") == by and TEAM_MODE:
        raise PermissionError("Separation of duties: the person who proposed a change cannot approve it")
    if decision == "reject":
        conn.execute("UPDATE proposal SET status='rejected', decided_by=?, decided_at=?, decision_note=? WHERE id=?", (by, db.now(), note, pid))
        db.audit(conn, by, "proposal.rejected", f"proposal:{pid}", {"note": note})
        conn.commit()
        return {"status": "rejected"}
    if not p["backtest_json"]:
        backtest(conn, pid)
    v, params = reconcile.active_ruleset(conn)
    new = apply_patch(params, json.loads(p["patch_json"]))
    nv = v + 1
    conn.execute("UPDATE ruleset SET active=0")
    conn.execute("INSERT INTO ruleset(version, created_at, created_by, approved_by, parent, params_json, note, active, proposal_id) VALUES (?,?,?,?,?,?,?,1,?)",
                 (nv, db.now(), p.get("created_by") or p["source"], by, v, json.dumps(new), p["title"], pid))
    conn.execute("UPDATE proposal SET status='approved', decided_by=?, decided_at=?, decision_note=? WHERE id=?", (by, db.now(), note, pid))
    db.audit(conn, by, "ruleset.activated", f"v{nv}", {"from": v, "proposal": pid, "title": p["title"], "changes": diff_params(params, new), "note": note})
    conn.commit()
    r = run(conn, by)
    return {"status": "approved", "version": nv, "run": r}


def rollback(conn, version: int, by: str, note: str) -> dict:
    if ROLE.get(by) != "approver":
        raise PermissionError("Only an approver can change the rules")
    old = db.one(conn, "SELECT * FROM ruleset WHERE version=?", (version,))
    if not old:
        raise ValueError("Unknown version")
    v, params = reconcile.active_ruleset(conn)
    conn.execute("UPDATE ruleset SET active=0")
    conn.execute("INSERT INTO ruleset(version, created_at, created_by, approved_by, parent, params_json, note, active) VALUES (?,?,?,?,?,?,?,1)",
                 (v + 1, db.now(), by, by, v, old["params_json"], f"Roll back to v{version}: {note}"))
    db.audit(conn, by, "ruleset.rollback", f"v{v + 1}", {"to": version, "note": note})
    conn.commit()
    return {"version": v + 1, "run": run(conn, by)}


# ------------------------------------------------------------------ overview / summary

def overview(conn) -> dict:
    r = reconcile.latest_run(conn)
    if not r:
        return {"run": None}
    stats = json.loads(r["stats_json"])
    rs = dict(conn.execute("SELECT review_state, COUNT(*) FROM recon_case WHERE run_id=? GROUP BY review_state", (r["id"],)).fetchall())
    pend_exc = db.rows(conn, """SELECT id, case_key, status, amount_cad, confidence, donor, primary_date FROM recon_case
                               WHERE run_id=? AND route='exception' AND review_state='pending' ORDER BY amount_cad DESC LIMIT 8""", (r["id"],))
    for p in pend_exc:
        p["label"] = STATUSES[p["status"]]["label"]
    acc = evaluate(conn, cases_from_run(conn, r["id"]))
    proposals = conn.execute("SELECT COUNT(*) FROM proposal WHERE status='open'").fetchone()[0]
    pend_n = conn.execute("SELECT COUNT(*) FROM recon_case WHERE run_id=? AND route='exception' AND review_state='pending'", (r["id"],)).fetchone()[0]
    eff = db.one(conn, "SELECT COUNT(*) n, SUM(review_seconds) s FROM review WHERE run_id=?", (r["id"],))
    from . import scheduler
    nxt = db.one(conn, "SELECT name, next_run_at FROM schedule WHERE enabled=1 ORDER BY next_run_at LIMIT 1")
    return {"run": {k: r[k] for k in ("id", "started_at", "ruleset_version", "period_start", "period_end", "triggered_by", "duration_ms", "trigger", "as_of")},
            "readiness": readiness(conn, r["id"]), "digest": digest_of(conn, r["id"]), "next_schedule": nxt,
            "risk_pending": risk_pending(conn, r["id"]),
            "inbox_waiting": len(scheduler.inbox_files(conn_ws(conn))) if conn_ws(conn) else 0,
            "stats": stats, "review_states": rs, "top_exceptions": pend_exc, "open_proposals": proposals, "pending_exceptions": pend_n,
            "learned_rules": conn.execute("SELECT COUNT(*) FROM proposal WHERE status='approved'").fetchone()[0],
            "open_by_status": {x["status"]: {"count": x["n"], "amount_cad": round(x["cad"] or 0, 2), "category": STATUSES[x["status"]]["category"],
                                             "label": STATUSES[x["status"]]["label"]}
                               for x in db.rows(conn, """SELECT status, COUNT(*) n, SUM(amount_cad) cad FROM recon_case WHERE run_id=?
                                                          AND review_state IN ('pending','rejected') GROUP BY status""", (r["id"],))},
            "accuracy": {k: acc.get(k) for k in ("has_key", "n", "status_accuracy", "link_accuracy", "full_accuracy", "exception_recall", "effects")},
            "review_effort": {"decisions": eff["n"], "seconds": eff["s"] or 0},
            "imports": db.rows(conn, "SELECT file_name, sheet, source_type, rows_new, rows_already_seen, imported_at, file_sha256 FROM import_batch ORDER BY id DESC LIMIT 12")}


def conn_ws(conn) -> str | None:
    return getattr(conn, "workspace", None)


def summary(conn) -> dict:
    ov = overview(conn)
    if not ov["run"]:
        return {"markdown": "No reconciliation has been run yet.", "data": ov}
    r, st = ov["run"], ov["stats"]
    run_id = r["id"]
    exc = db.rows(conn, """SELECT case_key, status, amount_cad, explanation, review_state, reviewed_by, final_status FROM recon_case
                          WHERE run_id=? AND category='exception' ORDER BY CASE review_state WHEN 'pending' THEN 0 ELSE 1 END, amount_cad DESC""", (run_id,))
    by_rev = db.rows(conn, "SELECT reviewer, action, COUNT(*) n FROM review WHERE run_id=? GROUP BY reviewer, action", (run_id,))
    files = db.rows(conn, "SELECT DISTINCT file_name, substr(file_sha256,1,12) sha FROM import_batch")
    matched = sum(v["count"] for k, v in st["by_status"].items() if k in MATCHED_STATUSES)
    rs = ov["review_states"]
    pending = rs.get("pending", 0) + rs.get("rejected", 0)
    lines = [
        f"# Donation reconciliation summary - {r['period_start']} to {r['period_end']}",
        "",
        f"Prepared by the Donation Reconciliation Assistant (run #{run_id}, rule set v{r['ruleset_version']}, {r['started_at'][:16].replace('T', ' ')} UTC). "
        "The assistant suggests; every match above the sign-off value and every exception is decided by a named reviewer.",
        "",
        "## Sources",
        *[f"- {f['file_name']} (sha256 {f['sha']}...)" for f in files],
        f"- Records: {st['records']['gift']} gifts, {st['records']['proc']} processor rows, {st['records']['bank']} bank lines, {st['records']['gl']} GL lines. "
        f"Repeated rows excluded from totals: {sum(st['duplicates'].values())}.",
        "",
        "## Headline",
        f"- {st['cases']} reconciliation items: **{matched} matched**, **{st['exceptions']} need attention** "
        f"(CAD {st['money_at_risk_cad']:,.2f} in exception items).",
        f"- Review progress: {rs.get('accepted', 0)} accepted, {rs.get('corrected', 0)} corrected, {rs.get('rejected', 0)} rejected, {rs.get('pending', 0)} pending.",
        f"- **{pending} item(s) remain unresolved.**" if pending else "- All items have been reviewed.",
        "",
        "## Bridge: processor gross to bank statement (CAD)",
        "| Step | Amount |", "|---|---:|",
        *[f"| {s['label']} | {s['amount']:,.2f} |" for s in st["bridge"]["steps"]],
        f"| **Explained bank total** | **{st['bridge']['computed']:,.2f}** |",
        f"| Bank statement total | {st['bridge']['bank_total']:,.2f} |",
        f"| Unexplained difference | {st['bridge']['unexplained']:,.2f} |",
        "",
        "## Items by outcome",
        "| Outcome | Items | CAD | What to do |", "|---|---:|---:|---|",
        *[f"| {v['label']} | {v['count']} | {v['amount_cad']:,.2f} | {STATUSES[k]['action']} |" for k, v in
          sorted(st["by_status"].items(), key=lambda kv: (STATUSES[kv[0]]["category"] != "exception", -kv[1]["count"]))],
        "",
        "## Exceptions",
    ]
    for e in exc[:40]:
        state = e["review_state"] if e["review_state"] == "pending" else f"{e['review_state']} by {e['reviewed_by']}"
        lines.append(f"- **{STATUSES[e['status']]['label']}** - {e['case_key']} - CAD {e['amount_cad']:,.2f} - _{state}_  \n  {e['explanation'][:400]}")
    if len(exc) > 40:
        lines.append(f"- ... and {len(exc) - 40} more (see the export).")
    if st.get("flags"):
        lines += ["", "## Risk signals", *[f"- {k.replace('_', ' ')}: {v}" for k, v in sorted(st["flags"].items(), key=lambda x: -x[1])]]
    acc = ov["accuracy"]
    if acc.get("has_key"):
        e = acc.get("effects") or {}
        lines += ["", "## Accuracy against the answer key",
                  f"- Status accuracy {acc['status_accuracy']:.1%}, link accuracy {acc['link_accuracy']:.1%}, exception recall {acc['exception_recall']:.1%} ({acc['n']} keyed items).",
                  f"- Incorrect matches (exception shown as matched): {e.get('false_match_n', 0)} (CAD {e.get('false_match_cad', 0):,.2f}). "
                  f"Missed matches (matched shown as exception): {e.get('missed_match_n', 0)} (CAD {e.get('missed_match_cad', 0):,.2f})."]
    lines += ["", "## Sign-off", *[f"- {b['reviewer']}: {b['n']} {b['action']}" for b in by_rev],
              "", "Reviewed and approved by: ______________________   Date: ____________"]
    return {"markdown": "\n".join(lines), "data": ov}


def export_xlsx(conn) -> bytes:
    run_id = latest_run_id(conn)
    wb = openpyxl.Workbook()
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F4E79")

    def sheet(title, header, data):
        ws = wb.create_sheet(title)
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill = head, fill
        for row in data:
            ws.append(row)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col[:200]) + 2))
        ws.freeze_panes = "A2"
        return ws

    wb.remove(wb.active)
    s = summary(conn)
    ws = sheet("Summary", ["Reconciliation summary"], [[l] for l in s["markdown"].split("\n")])
    ws.column_dimensions["A"].width = 140
    cases = db.rows(conn, "SELECT * FROM recon_case WHERE run_id=? ORDER BY category DESC, amount_cad DESC", (run_id,))
    sheet("Items", ["Case", "Outcome", "Route", "Confidence", "Amount", "Currency", "CAD", "Date", "Ref", "Channel", "Donor", "Link rule",
                    "Review", "Final outcome", "Reviewed by", "Reviewed at", "Explanation"],
          [[c["case_key"], STATUSES[c["status"]]["label"], c["route"], c["confidence"], c["amount"], c["currency"], c["amount_cad"], c["primary_date"],
            c["ref"], c["channel"], c["donor"], c["link_method"], c["review_state"], STATUSES.get(c["final_status"] or "", {}).get("label"),
            c["reviewed_by"], c["reviewed_at"], c["explanation"]] for c in cases])
    links = db.rows(conn, """SELECT rc.case_key, cl.uid, cl.source, cl.role, cl.method, cl.score, cl.allocated, s.file_name, s.sheet, s.row_number
        FROM case_link cl JOIN recon_case rc ON rc.id=cl.case_id
        LEFT JOIN source_row s ON s.uid = cl.uid AND s.source_type = CASE cl.source WHEN 'gift' THEN 'donation' WHEN 'proc' THEN 'processor' ELSE cl.source END
        WHERE cl.run_id=? ORDER BY rc.case_key""", (run_id,))
    sheet("Evidence links", ["Case", "Record", "Source", "Role", "Rule", "Score", "Allocated", "File", "Sheet", "Row"],
          [[l["case_key"], l["uid"], l["source"], l["role"], l["method"], l["score"], l["allocated"], l["file_name"], l["sheet"], l["row_number"]] for l in links])
    st = json.loads(db.one(conn, "SELECT stats_json FROM run WHERE id=?", (run_id,))["stats_json"])
    sheet("Bridge", ["Step", "CAD"], [[x["label"], x["amount"]] for x in st["bridge"]["steps"]] +
          [["Explained bank total", st["bridge"]["computed"]], ["Bank statement total", st["bridge"]["bank_total"]], ["Unexplained", st["bridge"]["unexplained"]]])
    sheet("Decisions", ["When", "Case", "Action", "Suggested", "Final", "Reviewer", "Role", "Basis", "Teach", "Reason"],
          [[r["at"], r["case_key"], r["action"], r["original_status"], r["final_status"], r["reviewer"], r["role"], r["basis"], r["teach"], r["reason"]]
           for r in db.rows(conn, "SELECT * FROM review ORDER BY id")])
    sheet("Audit trail", ["When", "Actor", "Event", "Entity", "Detail", "Hash"],
          [[a["at"], a["actor"], a["event"], a["entity"], a["detail_json"][:1000], a["hash"][:16]] for a in db.rows(conn, "SELECT * FROM audit ORDER BY id")])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ------------------------------------------------------------------ economics

HOSTING = {
    "laptop": {"label": "A laptop or office PC", "monthly": 0.0, "setup_hours": 4, "note": "Fine for a pilot; one person runs it."},
    "azure_small": {"label": "Azure App Service (small)", "monthly": 25.0, "setup_hours": 12, "note": "SQLite on Azure Files, Entra ID sign-in."},
    "azure_db": {"label": "Azure App Service + Azure PostgreSQL", "monthly": 90.0, "setup_hours": 20, "note": "Several teams, more users at once."},
    "aws": {"label": "AWS serverless", "monthly": 75.0, "setup_hours": 40, "note": "Lambda / Step Functions / Aurora Serverless (see the AWS diagram)."},
}
AI_COST = {
    "offline": {"label": "Built-in helper", "per_item": 0.0, "monthly": 0.0},
    "local": {"label": "Local Llama (own computer)", "per_item": 0.0, "monthly": 5.0},
    "claude": {"label": "Claude API", "per_item": 0.04, "monthly": 0.0},
}


def economics(conn, overrides: dict | None = None, hosting: str = "azure_small", ai_choice: str = "offline", volume: int | None = None) -> dict:
    """Staff time and cash, before vs after, at a stated volume - time released is kept apart from cash."""
    e = dict(ECONOMICS_DEFAULT)
    e.update(db.get_setting(conn, "economics", {}) or {})
    e.update(overrides or {})
    h, a = HOSTING.get(hosting, HOSTING["azure_small"]), AI_COST.get(ai_choice, AI_COST["offline"])
    r = reconcile.latest_run(conn)
    routes = Counter()
    if r:
        routes = Counter(dict(conn.execute("SELECT route, COUNT(*) FROM recon_case WHERE run_id=? AND case_key NOT LIKE 'PAYOUT:%' AND case_key NOT LIKE 'BATCH:%' GROUP BY route", (r["id"],)).fetchall()))
    n = sum(routes.values()) or 1
    share = {k: routes.get(k, 0) / n for k in ("bulk", "signoff", "exception")}
    measured = db.one(conn, "SELECT AVG(review_seconds) a, COUNT(*) n FROM review WHERE review_seconds IS NOT NULL AND basis != 'bulk'")
    rate = e["staff_hourly_cad"]
    setup_hours = e["setup_hours"] + h["setup_hours"]
    setup_cost = setup_hours * rate + e["setup_cash_cad"]
    ai_share = e["ai_call_share"]

    def at(v: int) -> dict:
        base_h = v * e["baseline_minutes_per_txn"] / 60 + v * share["exception"] * e["baseline_minutes_per_exception"] / 60
        review_h = v * (share["bulk"] * e["bulk_seconds_per_item"] / 3600 + share["signoff"] * e["signoff_minutes_per_item"] / 60 +
                        share["exception"] * e["exception_minutes_per_item"] / 60)
        asst_h = review_h + e["maintenance_hours_month"]
        ai_cash = v * ai_share * a["per_item"] + a["monthly"]
        cash = h["monthly"] + ai_cash
        released = base_h - asst_h
        net = released * rate - cash
        return {"volume": v, "baseline_hours": round(base_h, 1), "assisted_hours": round(asst_h, 1), "review_hours": round(review_h, 1),
                "hours_released": round(released, 1), "cash_cost_cad": round(cash, 2), "value_of_time_cad": round(released * rate, 2),
                "net_monthly_value_cad": round(net, 2), "payback_months": round(setup_cost / net, 1) if net > 0 else None,
                "fixed_monthly_cad": round(h["monthly"] + a["monthly"] + e["maintenance_hours_month"] * rate, 2),
                "variable_monthly_cad": round(review_h * rate + v * ai_share * a["per_item"], 2)}

    rows = [at(v) for v in e["volumes"]]
    vol = volume or (r and conn.execute("SELECT COUNT(*) FROM donation WHERE active=1").fetchone()[0]) or 3000
    cur = at(int(vol))
    breakeven = None
    for v in range(50, 50001, 50):
        if at(v)["net_monthly_value_cad"] > 0:
            breakeven = v
            break
    flat = [{"label": f"Hosting - {h['label']}", "cad": h["monthly"]}, {"label": "Upkeep (rules, files, checks)", "cad": round(e["maintenance_hours_month"] * rate, 2),
             "hours": e["maintenance_hours_month"]}]
    if a["monthly"]:
        flat.append({"label": f"AI - {a['label']} (electricity)", "cad": a["monthly"]})
    grows = [{"label": "Reviewing exceptions", "hours": round(vol * share["exception"] * e["exception_minutes_per_item"] / 60, 1)},
             {"label": "Signing off bigger matches", "hours": round(vol * share["signoff"] * e["signoff_minutes_per_item"] / 60, 1)},
             {"label": "One-click approvals", "hours": round(vol * share["bulk"] * e["bulk_seconds_per_item"] / 3600, 1)}]
    if a["per_item"]:
        grows.append({"label": f"AI calls ({ai_share:.0%} of items × ${a['per_item']:.2f})", "cad": round(vol * ai_share * a["per_item"], 2)})
    return {"assumptions": e, "route_share": {k: round(v, 4) for k, v in share.items()}, "setup_cost_cad": round(setup_cost, 2), "setup_hours": setup_hours,
            "rows": rows, "current": cur, "volume": int(vol), "breakeven_volume": breakeven, "hosting": {"key": hosting, **h}, "ai": {"key": ai_choice, **a},
            "hosting_options": HOSTING, "ai_options": AI_COST, "flat": flat, "grows": grows,
            "measured_review_seconds": round(measured["a"], 1) if measured and measured["a"] else None,
            "measured_reviews": measured["n"] if measured else 0}


def benchmarks() -> dict | None:
    p = Path(db.ROOT) / "data" / "benchmarks.json"
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ assignment (admin divides the work)

def _require_admin(by: str) -> None:
    if ROLE.get(by) != "approver":
        raise PermissionError("Only a Finance Manager / Director can assign work to others")


def assign(conn, case_ids: list[int], assignee: str | None, by: str) -> dict:
    """Assign items to an associate. Admins can assign anyone; associates can take unassigned items."""
    if assignee and assignee not in ROLE:
        raise ValueError("Unknown person")
    n = 0
    for cid in case_ids:
        c = db.one(conn, "SELECT id, case_key, assignee FROM recon_case WHERE id=?", (cid,))
        if not c:
            continue
        if ROLE.get(by) != "approver" and not (assignee == by and c["assignee"] in (None, by)) and not (assignee is None and c["assignee"] == by):
            raise PermissionError("You can take unassigned items or release your own; ask a manager to re-assign others")
        if assignee:
            conn.execute("""INSERT INTO assignment(case_key, assignee, assigned_by, assigned_at) VALUES (?,?,?,?)
                            ON CONFLICT(case_key) DO UPDATE SET assignee=excluded.assignee, assigned_by=excluded.assigned_by, assigned_at=excluded.assigned_at""",
                         (c["case_key"], assignee, by, db.now()))
        else:
            conn.execute("DELETE FROM assignment WHERE case_key=?", (c["case_key"],))
        conn.execute("UPDATE recon_case SET assignee=? WHERE case_key=? AND run_id=?", (assignee, c["case_key"], latest_run_id(conn)))
        n += 1
    db.audit(conn, by, "work.assigned", f"{n} item(s)", {"to": assignee, "cases": case_ids[:50]})
    conn.commit()
    return {"assigned": n, "to": assignee}


def auto_assign(conn, by: str, people: list[str], scope: str = "exception", strategy: str = "balanced") -> dict:
    """Share pending, unassigned items fairly. balanced = equal number each, big items spread; by_type = same kind to the same person."""
    _require_admin(by)
    people = [p for p in people if p in ROLE]
    if not people:
        raise ValueError("Choose at least one person")
    run_id = latest_run_id(conn)
    routes = {"exception": ("exception",), "signoff": ("signoff",), "all": ("exception", "signoff")}[scope]
    items = db.rows(conn, f"""SELECT id, case_key, status, amount_cad FROM recon_case WHERE run_id=? AND review_state='pending'
                              AND assignee IS NULL AND route IN ({','.join('?' * len(routes))}) ORDER BY amount_cad DESC""", (run_id, *routes))
    load = {p: 0.0 for p in people}
    owner_of_type: dict[str, str] = {}
    plan: dict[str, list[int]] = {p: [] for p in people}
    for it in items:
        if strategy == "by_type":
            who = owner_of_type.get(it["status"]) or min(load, key=lambda p: (len(plan[p]), load[p]))
            owner_of_type[it["status"]] = who
        else:
            # Largest items first, each to whoever has the fewest items (then the least value):
            # even counts, and the big ones spread across people.
            who = min(load, key=lambda p: (len(plan[p]), load[p]))
        plan[who].append(it["id"])
        load[who] += it["amount_cad"] or 0
    for who, ids in plan.items():
        if ids:
            assign(conn, ids, who, by)
    return {"assigned": sum(len(v) for v in plan.values()), "plan": {p: {"items": len(v), "cad": round(load[p], 2)} for p, v in plan.items()}}


def team(conn) -> dict:
    run_id = latest_run_id(conn)
    today = db.now()[:10]
    out = []
    for u in USERS:
        a = db.one(conn, """SELECT COUNT(*) n, SUM(CASE WHEN review_state='pending' THEN 1 ELSE 0 END) pending,
                            SUM(CASE WHEN review_state='pending' AND route='exception' THEN 1 ELSE 0 END) exc,
                            SUM(CASE WHEN review_state='pending' THEN amount_cad ELSE 0 END) cad
                            FROM recon_case WHERE run_id=? AND assignee=?""", (run_id, u["name"]))
        d = db.one(conn, "SELECT COUNT(*) n, AVG(review_seconds) s FROM review WHERE reviewer=? AND substr(at,1,10)=?", (u["name"], today))
        out.append({**u, "assigned": a["n"] or 0, "pending": a["pending"] or 0, "pending_exceptions": a["exc"] or 0,
                    "pending_cad": round(a["cad"] or 0, 2), "decided_today": d["n"] or 0, "avg_seconds": round(d["s"] or 0, 1)})
    un = db.one(conn, "SELECT COUNT(*) n FROM recon_case WHERE run_id=? AND assignee IS NULL AND review_state='pending' AND route != 'bulk'", (run_id,))
    return {"people": out, "unassigned_pending": un["n"]}


# ------------------------------------------------------------------ presence (who else is looking)

def presence(conn, user: str, case_key: str | None) -> list[dict]:
    if case_key:
        conn.execute("INSERT INTO viewer(person, case_key, at) VALUES (?,?,?) ON CONFLICT(person, case_key) DO UPDATE SET at=excluded.at", (user, case_key, db.now()))
        conn.commit()
    cutoff = (datetime_now() - timedelta(seconds=45)).isoformat()
    return db.rows(conn, "SELECT person AS user, at FROM viewer WHERE case_key=? AND person != ? AND at >= ?", (case_key, user, cutoff))


def datetime_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0)


from datetime import timedelta  # noqa: E402


# ------------------------------------------------------------------ month-end readiness

def readiness(conn, run_id: int) -> dict:
    """0-100 'are we ready to close?' score, with the parts that make it up."""
    tot = db.one(conn, """SELECT COUNT(*) n, SUM(CASE WHEN review_state IN ('accepted','corrected') THEN 1 ELSE 0 END) done,
                          SUM(CASE WHEN category='exception' THEN amount_cad ELSE 0 END) exc_cad,
                          SUM(CASE WHEN category='exception' AND review_state IN ('accepted','corrected') THEN amount_cad ELSE 0 END) exc_done_cad,
                          SUM(CASE WHEN review_state='pending' AND flags_json LIKE '%"severity": "high"%' THEN 1 ELSE 0 END) risky
                          FROM recon_case WHERE run_id=?""", (run_id,))
    st = json.loads(db.one(conn, "SELECT stats_json FROM run WHERE id=?", (run_id,))["stats_json"])
    props = conn.execute("SELECT COUNT(*) FROM proposal WHERE status='open'").fetchone()[0]
    ok_audit = db.verify_audit(conn)["ok"]
    parts = [
        {"label": "Items decided", "weight": 40, "score": (tot["done"] or 0) / (tot["n"] or 1)},
        {"label": "Exception value resolved", "weight": 30, "score": (tot["exc_done_cad"] or 0) / (tot["exc_cad"] or 1) if tot["exc_cad"] else 1.0},
        {"label": "Bank statement fully explained", "weight": 10, "score": 1.0 if abs(st["bridge"]["unexplained"]) < 0.005 else 0.0},
        {"label": "No unreviewed risk signals", "weight": 10, "score": 1.0 if not tot["risky"] else max(0.0, 1 - (tot["risky"] or 0) / 10)},
        {"label": "Rule proposals decided", "weight": 5, "score": 1.0 if not props else 0.0},
        {"label": "Audit trail intact", "weight": 5, "score": 1.0 if ok_audit else 0.0},
    ]
    score = round(sum(p["weight"] * p["score"] for p in parts))
    return {"score": score, "parts": [{**p, "score": round(p["score"], 3)} for p in parts],
            "label": "Ready to close" if score >= 95 else "Nearly there" if score >= 75 else "Work in progress" if score >= 40 else "Just started"}


def digest_of(conn, run_id: int | None = None) -> dict | None:
    run_id = run_id or latest_run_id(conn)
    r = db.one(conn, "SELECT json FROM digest WHERE run_id=?", (run_id,)) if run_id else None
    return json.loads(r["json"]) if r else None


def workload(conn, user: str | None) -> dict:
    """Pending work split three ways: mine, unassigned, whole team - per route."""
    run_id = latest_run_id(conn)
    out = {k: {"exception": 0, "signoff": 0, "bulk": 0, "total": 0, "cad": 0.0} for k in ("mine", "unassigned", "team")}
    if not run_id:
        return out
    for r in db.rows(conn, """SELECT assignee, route, COUNT(*) n, SUM(amount_cad) cad FROM recon_case
                              WHERE run_id=? AND review_state IN ('pending','rejected') GROUP BY assignee, route""", (run_id,)):
        keys = ["team"] + (["mine"] if user and r["assignee"] == user else []) + (["unassigned"] if r["assignee"] is None else [])
        for k in keys:
            out[k][r["route"]] += r["n"]
            out[k]["total"] += r["n"]
            out[k]["cad"] = round(out[k]["cad"] + (r["cad"] or 0), 2)
    return out


# ------------------------------------------------------------------ donors: recurring and trusted, for outreach

DONOR_PROBLEMS = {"REFUND": "a gift was refunded", "CHARGEBACK": "a card payment was disputed", "PAD_RETURN": "a monthly debit bounced",
                  "DOUBLE_CHARGE": "may have been charged twice", "UNUSUAL": "unusual activity", "AMOUNT_MISMATCH": "an amount did not agree"}
CLEAN = MATCHED_STATUSES | {"IN_TRANSIT"}


def risk_pending(conn, run_id: int) -> int:
    """Open items carrying a fraud / error pattern - the same count the Risk & fraud page shows."""
    from .risk import FRAUD
    n = 0
    for r in db.rows(conn, "SELECT flags_json FROM recon_case WHERE run_id=? AND review_state IN ('pending','rejected') AND flags_json != '[]'", (run_id,)):
        if any(f["code"] in FRAUD for f in json.loads(r["flags_json"] or "[]")):
            n += 1
    return n


def donors(conn) -> dict:
    """Group every gift by donor. Recurring = gave in 2+ different months (or 3+ gifts). Trusted = recurring and every gift
    reconciled cleanly (no refunds, disputes, failed debits or risk signals). Only names are held here - look donors up in the CRM."""
    run_id = latest_run_id(conn)
    case_of = {}
    if run_id:
        for r in db.rows(conn, """SELECT cl.uid, rc.status, rc.flags_json FROM case_link cl JOIN recon_case rc ON rc.id = cl.case_id
                                  WHERE cl.run_id = ? AND cl.uid LIKE 'gift:%'""", (run_id,)):
            case_of[r["uid"]] = r
    fx = {}
    for r in db.rows(conn, "SELECT date, currency, rate FROM fx_rate"):
        fx.setdefault(r["currency"], []).append((r["date"], r["rate"]))
    by: dict[str, dict] = {}
    for g in db.rows(conn, "SELECT uid, nid, date, donor, amount, currency, channel FROM donation WHERE active = 1"):
        name = (g["donor"] or "").strip()
        if not name or g["amount"] is None:
            continue
        d = by.setdefault(name.lower(), {"donor": name, "gifts": [], "issues": set(), "risk": False})
        case = case_of.get(g["uid"])
        st = case["status"] if case else None
        if st in DONOR_PROBLEMS:
            d["issues"].add(DONOR_PROBLEMS[st])
        if case and any(f.get("severity") == "high" for f in json.loads(case["flags_json"] or "[]")):
            d["risk"] = True
        d["gifts"].append({**g, "status": st, "clean": st in CLEAN})
    out = []
    for d in by.values():
        gs = sorted(d["gifts"], key=lambda x: x["date"] or "")
        months = {(x["date"] or "")[:7] for x in gs if x["date"]}
        cad = round(sum(x["amount"] for x in gs if x["currency"] == "CAD"), 2)
        other = {}
        for x in gs:
            if x["currency"] != "CAD":
                other[x["currency"]] = round(other.get(x["currency"], 0) + x["amount"], 2)
        recurring = len(months) >= 2 or len(gs) >= 3
        trusted = recurring and not d["issues"] and not d["risk"] and all(x["clean"] for x in gs)
        chan = Counter(x["channel"] or "-" for x in gs).most_common(1)[0][0]
        ccy = Counter(x["currency"] for x in gs).most_common(1)[0][0]
        segment = "needs_care" if (d["issues"] or d["risk"]) else "trusted" if trusted else "recurring" if recurring else "one_off"
        why = {"trusted": f"Loyal: {len(gs)} gifts over {len(months)} month(s), every one reconciled cleanly - thank and steward",
               "recurring": "Gives regularly - one gift is still being checked, so confirm before a thank-you",
               "needs_care": "Check in with care: " + ", ".join(sorted(d["issues"] | ({"a risk signal"} if d["risk"] else set()))),
               "one_off": "First-time or one-off donor"}[segment]
        out.append({"donor": d["donor"], "segment": segment, "gifts": len(gs), "months": len(months), "total_cad": cad, "other_currency": other,
                    "first_gift": gs[0]["date"], "last_gift": gs[-1]["date"], "usual_channel": chan, "usual_currency": ccy,
                    "channels": sorted({x["channel"] or "-" for x in gs}), "reach_out": why})
    order = {"trusted": 0, "recurring": 1, "needs_care": 2, "one_off": 3}
    out.sort(key=lambda x: (order[x["segment"]], -x["gifts"], -(x["total_cad"] or 0)))
    counts = Counter(x["segment"] for x in out)
    return {"donors": out, "counts": {k: counts.get(k, 0) for k in order}, "total": len(out)}


DONOR_COLUMNS = [("donor", "Donor"), ("segment", "Group"), ("gifts", "Gifts"), ("months", "Months given"), ("total_cad", "Total (CAD)"),
                 ("first_gift", "First gift"), ("last_gift", "Last gift"), ("usual_channel", "Usual channel"), ("usual_currency", "Usual currency"),
                 ("reach_out", "Why reach out")]
SEGMENT_LABEL = {"trusted": "Trusted", "recurring": "Recurring", "needs_care": "Needs care", "one_off": "One-off"}


def donors_export(conn, segment: str = "trusted,recurring", fmt: str = "xlsx") -> bytes:
    keep = set(segment.split(",")) if segment and segment != "all" else None
    rows = [d for d in donors(conn)["donors"] if keep is None or d["segment"] in keep]
    if fmt == "csv":
        import csv as _csv
        buf = io.StringIO()
        w = _csv.writer(buf)
        w.writerow([h for _, h in DONOR_COLUMNS])
        for d in rows:
            w.writerow([SEGMENT_LABEL[d[k]] if k == "segment" else d[k] for k, _ in DONOR_COLUMNS])
        return buf.getvalue().encode("utf-8-sig")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Donors to contact"
    ws.append([h for _, h in DONOR_COLUMNS])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F6FD1")
    for d in rows:
        ws.append([SEGMENT_LABEL[d[k]] if k == "segment" else d[k] for k, _ in DONOR_COLUMNS])
    for col, width in zip("ABCDEFGHIJ", (28, 12, 8, 13, 13, 12, 12, 16, 14, 70)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
