"""Run the reconciliation end to end and persist the results."""
from __future__ import annotations

import bisect
import json
import logging
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from .. import db, logs
from . import anomaly, matcher, records

log = logs.get("engine.run")
from .classify import Ctx, classify_group, classify_orphan_bank, classify_orphan_gl, classify_payment
from .params import DEFAULT_PARAMS, deep_merge
from .statuses import STATUSES


# ------------------------------------------------------------------ rulesets

def active_ruleset(conn) -> tuple[int, dict]:
    r = db.one(conn, "SELECT * FROM ruleset WHERE active=1 ORDER BY version DESC LIMIT 1")
    if not r:
        conn.execute("INSERT INTO ruleset(version, created_at, created_by, approved_by, parent, params_json, note, active) VALUES (1,?,?,?,?,?,?,1)",
                     (db.now(), "system", "system (initial defaults)", None, json.dumps(DEFAULT_PARAMS), "Initial rule set"))
        db.audit(conn, "system", "ruleset.created", "v1", {"note": "Initial rule set"})
        conn.commit()
        return 1, deep_merge(DEFAULT_PARAMS, {})
    return r["version"], deep_merge(DEFAULT_PARAMS, json.loads(r["params_json"]))


def rule_stats(conn) -> dict:
    return {r["status"]: r for r in db.rows(conn, "SELECT * FROM rule_stat")}


def link_memory(conn) -> list[dict]:
    return db.rows(conn, "SELECT uid, case_key, action FROM link_memory WHERE active=1 ORDER BY id")


# ------------------------------------------------------------------ helpers

def fx_lookup_factory(conn, params):
    table: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for r in db.rows(conn, "SELECT date, currency, rate FROM fx_rate ORDER BY date"):
        table[r["currency"]].append((date.fromisoformat(r["date"]), r["rate"]))
    look = params["fx"]["rate_lookback_days"]
    keys = {c: [d for d, _ in v] for c, v in table.items()}

    def fx(ccy: str, d: Optional[date]):
        if ccy not in table or d is None:
            return None
        i = bisect.bisect_right(keys[ccy], d) - 1
        if i >= 0 and (d - keys[ccy][i]).days <= look:
            return table[ccy][i][1], keys[ccy][i].isoformat()
        j = i + 1
        if j < len(keys[ccy]) and (keys[ccy][j] - d).days <= look:
            return table[ccy][j][1], keys[ccy][j].isoformat()
        return None
    return fx


def infer_period(recs) -> tuple[Optional[date], Optional[date], Optional[date]]:
    """(period start, period end, data cut-off).

    The cut-off is the last date the bank statement covers. Deposits not expected until after
    it are 'not yet due' (in transit), not missing - this is what makes daily runs mid-month safe.
    """
    ds = [r.date for r in recs["gift"] + recs["proc"] if r.date]
    if not ds:
        return None, None, None
    (y, m), _ = Counter((d.year, d.month) for d in ds).most_common(1)[0]
    start = date(y, m, 1)
    end = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    bank_ds = [r.date for r in recs["bank"] if r.date]
    if bank_ds and max(bank_ds) > end:
        end = max(bank_ds)
    as_of = min(end, max(bank_ds)) if bank_ds else end
    return start, end, as_of


# ------------------------------------------------------------------ engine

def run_engine(conn, params: dict, memory: Optional[list] = None, stats_in: Optional[dict] = None,
               period: tuple = (None, None)) -> dict:
    t0 = time.time()
    with logs.timed(log, "load records", logging.DEBUG):
        recs = records.load(conn, params)
    log.info("loaded %s records (%s repeated rows excluded)", {k: len(v) for k, v in recs.items()},
             sum(1 for v in recs.values() for r in v if r.dup_of))
    memory = link_memory(conn) if memory is None else memory
    with logs.timed(log, "link records", logging.DEBUG):
        chains, groups = matcher.build_chains(recs, params, memory)
    fx = fx_lookup_factory(conn, params)
    p_start, p_end, as_of = (period[0], period[1], period[1]) if period[1] else infer_period(recs)
    book = records.load_payouts(conn)
    proc_by_nid = {}
    for r in recs["proc"]:
        if not r.dup_of:
            proc_by_nid.setdefault(r.nid, r)
    ctx = Ctx(params, fx, as_of, rule_stats(conn) if stats_in is None else stats_in, {}, groups, book, proc_by_nid)
    ctx.anomalies = anomaly.detect(chains, params, ctx.to_cad)
    cases = [classify_group(g, ctx) for g in groups.values()]
    for c in chains.values():
        if c.kind == "orphan_bank":
            cases.append(classify_orphan_bank(c, ctx))
        elif c.kind == "orphan_gl":
            cases.append(classify_orphan_gl(c, ctx))
        else:
            cases.append(classify_payment(c, ctx))
    stats = compute_stats(cases, recs, groups)
    if log.isEnabledFor(logging.DEBUG):
        for c in cases:
            log.debug("case %-24s -> %-20s conf=%.3f band=%s route=%s link=%s flags=%s", c["case_key"], c["status"], c["confidence"],
                      c.get("band"), c["route"], c["link_method"], [f["code"] for f in c["flags"]])
    log.info("classified %d items in %d ms (cut-off %s) | %s | routes %s | unexplained %.2f", len(cases), int((time.time() - t0) * 1000), as_of,
             {k: v["count"] for k, v in sorted(stats["by_status"].items(), key=lambda kv: -kv[1]["count"])}, stats["by_route"],
             stats["bridge"]["unexplained"])
    stats["as_of"] = as_of.isoformat() if as_of else None
    return {"cases": cases, "stats": stats, "records": recs, "period": (p_start, p_end), "as_of": as_of,
            "duration_ms": int((time.time() - t0) * 1000)}


def compute_stats(cases: list[dict], recs, groups) -> dict:
    by_status = defaultdict(lambda: {"count": 0, "amount_cad": 0.0})
    by_route = Counter()
    for c in cases:
        by_status[c["status"]]["count"] += 1
        by_status[c["status"]]["amount_cad"] += c["amount_cad"]
        by_route[c["route"]] += 1
    prim = {k: [r for r in v if not r.dup_of] for k, v in recs.items()}
    dups = {k: sum(1 for r in v if r.dup_of) for k, v in recs.items()}

    # Bridge from processor gross to the bank statement (CAD).
    br = defaultdict(float)
    sank = defaultdict(lambda: defaultdict(float))
    for c in cases:
        m = c["money"]
        if c["case_key"].startswith(("PAYOUT:", "BATCH:")):
            v = round((m.get("deposit") or 0) - (m.get("expected") or 0), 2)
            br["variances"] += v
            continue
        if c["case_key"].startswith("ORPHAN:bank"):
            br["unmatched_bank"] += c["amount_cad"]
            continue
        if m.get("gross") is None and m.get("expected") is None:
            continue
        rate = m.get("fx_implied") or m.get("fx_documented") or 1.0
        if m.get("currency") == "CAD":
            rate = 1.0
        chan = c["channel"] or "Other"
        proc = m.get("gross") is not None or m.get("refunds") is not None
        if proc:
            gross = (m.get("gross") or 0) * rate
            fee = (m.get("fee") or 0) * rate
            ref = ((m.get("refunds") or 0) + (m.get("disputes") or 0)) * rate
            br["gross"] += gross
            br["fees"] += fee
            br["refunds"] += ref
            exp = (m.get("expected") or 0) * rate
            node = c["channel"] if c["channel"] in ("Fundraise Up", "CanadaHelps", "PAD") else (c["channel"] or "Processor")
            sank[node]["gross"] += gross
            sank[node]["fees"] += -fee
            sank[node]["refunds"] += -ref
        elif m.get("direct") and c["channel"] == "Stock":
            # gift of shares: receipted value in; sale proceeds (any price) or 'awaiting sale' out
            exp = m.get("expected") or 0
            br["stock"] += exp
            sank["Stock gifts"]["gross"] += exp
            dep = m.get("deposit")
            if dep is not None:
                br["stock_gain"] += round(dep - exp, 2)
                sank["Stock gifts"]["deposited"] += dep
            else:
                br["stock_pending"] -= exp
                sank["Stock gifts"]["missing"] += exp
            continue
        elif m.get("direct"):
            exp = m.get("expected") or 0
            br["direct"] += exp
            sank["Cheque / e-transfer"]["gross"] += exp
            node = "Cheque / e-transfer"
        else:
            # A gift whose money reached the bank but whose processor record is missing still explains that deposit.
            if m.get("deposit") is not None:
                br["no_processor"] += m["deposit"]
                sank["Processor record missing"]["gross"] += m["deposit"]
                sank["Processor record missing"]["deposited"] += m["deposit"]
            continue
        dep = m.get("deposit")
        if m.get("returns"):
            br["returns"] += m["returns"]
            sank[node]["returned"] += -m["returns"]
        if dep is not None:
            br["variances"] += round(dep - exp, 2) if m.get("deposit_currency") == m.get("currency") or rate == 1.0 else 0.0
            sank[node]["deposited"] += dep
        elif c["status"] == "IN_TRANSIT":
            br["in_transit"] -= exp
            sank[node]["in_transit"] += exp
        elif abs(exp) > 0.004:
            br["missing"] -= exp
            sank[node]["missing"] += exp
    bank_total = round(sum(b.amount for b in prim["bank"]), 2)
    steps = [
        ("Gross collected by processors", br["gross"]),
        ("Processor fees", br["fees"]),
        ("Refunds & chargebacks", br["refunds"]),
        ("Cheques & e-transfers (no processor)", br["direct"]),
        ("Deposits without a processor record", br["no_processor"]),
        ("Gifts of shares (receipted value)", br["stock"]),
        ("Shares not sold yet", br["stock_pending"]),
        ("Gain / loss when shares were sold", br["stock_gain"]),
        ("Not yet deposited - in transit", br["in_transit"]),
        ("Not deposited - missing / unresolved", br["missing"]),
        ("Returned payments", br["returns"]),
        ("Variances (deposit / payout)", br["variances"]),
        ("Unmatched bank items", br["unmatched_bank"]),
    ]
    computed = round(sum(v for _, v in steps), 2)
    conf_hist = defaultdict(lambda: Counter())
    for c in cases:
        conf_hist[min(9, int(c["confidence"] * 10))][c["route"]] += 1
    flags = Counter(f["code"] for c in cases for f in c["flags"])
    return {
        "cases": len(cases),
        "by_status": {k: {"count": v["count"], "amount_cad": round(v["amount_cad"], 2), "label": STATUSES[k]["label"],
                          "category": STATUSES[k]["category"], "color": STATUSES[k]["color"]} for k, v in by_status.items()},
        "by_route": dict(by_route),
        "records": {k: len(v) for k, v in recs.items()},
        "duplicates": dups,
        "totals": {
            "gifts_cad": round(sum(_cad(g) for g in prim["gift"]), 2),
            "gift_count": len(prim["gift"]),
            "processor_gross": round(sum(p.gross for p in prim["proc"] if p.type == "Charge"), 2),
            "processor_fees": round(sum(p.fee for p in prim["proc"]), 2),
            "bank_total": bank_total,
            "gl_revenue": round(sum(e.amount for e in prim["gl"] if "Revenue" in e.account), 2),
            "currencies": sorted({g.currency for g in prim["gift"]} | {p.currency for p in prim["proc"]}),
        },
        "bridge": {"steps": [{"label": l, "amount": round(v, 2)} for l, v in steps], "computed": computed,
                   "bank_total": bank_total, "unexplained": round(bank_total - computed, 2)},
        "sankey": {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in sank.items()},
        "confidence_hist": [{"bin": f"{i/10:.1f}-{(i+1)/10:.1f}", **dict(conf_hist[i])} for i in range(10)],
        "flags": dict(flags),
        "exceptions": sum(1 for c in cases if c["route"] == "exception"),
        "money_at_risk_cad": round(sum(c["amount_cad"] for c in cases if c["category"] == "exception"), 2),
    }


def _cad(g):
    return g.amount  # gifts are displayed in their own currency; FX handled per case


# ------------------------------------------------------------------ persistence

def run_and_store(conn, actor: str = "system", ai_hook=None, trigger: str = "manual") -> dict:
    version, params = active_ruleset(conn)
    res = run_engine(conn, params)
    p_start, p_end = res["period"]
    prev = latest_run(conn)
    prev_cases = {r["case_key"]: r for r in db.rows(conn, "SELECT case_key, status, category, first_seen, review_state FROM recon_case WHERE run_id=?",
                                                     (prev["id"],))} if prev else {}
    assignees = dict(conn.execute("SELECT case_key, assignee FROM assignment").fetchall())
    started = db.now()
    cur = conn.execute("INSERT INTO run(started_at, finished_at, ruleset_version, period_start, period_end, triggered_by, stats_json, duration_ms, trigger, as_of) VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (started, db.now(), version, p_start.isoformat() if p_start else None, p_end.isoformat() if p_end else None,
                        actor, json.dumps(res["stats"]), res["duration_ms"], trigger, res["as_of"].isoformat() if res["as_of"] else None))
    run_id = cur.lastrowid
    last_reviews = {r["case_key"]: r for r in db.rows(conn, """
        SELECT r.* FROM review r JOIN (SELECT case_key, MAX(id) mid FROM review GROUP BY case_key) x ON r.id = x.mid""")}
    if ai_hook:
        ai_hook(params, res["cases"])
    for c in res["cases"]:
        rv = last_reviews.get(c["case_key"])
        state, final, by, at, note = "pending", None, None, None, None
        if rv:
            if rv["fingerprint"] == c["fingerprint"] and rv["action"] in ("accept", "correct", "reject"):
                state = {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[rv["action"]]
                final, by, at = rv["final_status"], rv["reviewer"], rv["at"]
                note = f"Carried forward from review on {rv['at'][:10]}"
                if final and final != c["status"] and state == "accepted":
                    note += f"; engine now suggests {STATUSES[c['status']]['label']}"
            else:
                note = f"Evidence changed since the last review on {rv['at'][:10]} - please re-check"
        pc = prev_cases.get(c["case_key"])
        if pc and pc["category"] != "matched" and c["category"] == "matched":
            note = (note + "; " if note else "") + f"Resolved since run #{prev['id']} (was {STATUSES[pc['status']]['label']})"
        c["_first_seen"] = (pc["first_seen"] if pc and pc["first_seen"] else started)
        c["_prev_status"] = pc["status"] if pc else None
        cid = conn.execute("""INSERT INTO recon_case(run_id, case_key, status, category, route, confidence, confidence_json, flags_json,
                 checks_json, explanation, amount, currency, amount_cad, primary_date, ref, channel, donor, link_method, fingerprint,
                 candidates_json, ai_json, money_json, review_state, final_status, reviewed_by, reviewed_at, review_note,
                 first_seen, prev_status, assignee, band, guidance_json)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (run_id, c["case_key"], c["status"], c["category"], c["route"], c["confidence"], json.dumps(c["breakdown"]),
                            json.dumps(c["flags"]), json.dumps(c["checks"]), c["explanation"], c["amount"], c["currency"], c["amount_cad"],
                            c["date"], c["ref"], c["channel"], c["donor"], c["link_method"], c["fingerprint"],
                            json.dumps(c["candidates"]), json.dumps(c.get("ai")) if c.get("ai") else None, json.dumps(c["money"]),
                            state, final, by, at, note, c["_first_seen"], c["_prev_status"], assignees.get(c["case_key"]),
                            c.get("band"), json.dumps(c.get("guidance") or []))).lastrowid
        conn.executemany("INSERT INTO case_link(run_id, case_id, uid, source, role, method, score, allocated) VALUES (?,?,?,?,?,?,?,?)",
                         [(run_id, cid, l["uid"], l["source"], l["role"], l["method"], l.get("score"), l.get("allocated")) for l in c["links"]])
    dg = digest(conn, run_id, prev["id"] if prev else None)
    log.info("run #%d stored (rule set v%d, trigger %s, by %s): %d new exceptions, %d resolved, %d still open",
             run_id, version, trigger, actor, dg["counts"]["new_exceptions"], dg["counts"]["resolved"], dg["counts"]["still_open"])
    conn.execute("INSERT INTO digest(run_id, json) VALUES (?,?) ON CONFLICT(run_id) DO UPDATE SET json=excluded.json", (run_id, json.dumps(dg)))
    db.audit(conn, actor, "run.completed", f"run:{run_id}", {"ruleset": version, "cases": len(res["cases"]), "trigger": trigger,
                                                              "new_exceptions": dg["counts"]["new_exceptions"], "resolved": dg["counts"]["resolved"],
                                                              "by_status": {k: v["count"] for k, v in res["stats"]["by_status"].items()},
                                                              "duration_ms": res["duration_ms"]})
    conn.commit()
    return {"run_id": run_id, "ruleset_version": version, "stats": res["stats"], "duration_ms": res["duration_ms"], "digest": dg["counts"]}


def digest(conn, run_id: int, prev_id: Optional[int]) -> dict:
    """What changed since the previous run: new exceptions, resolved items, still open (with age)."""
    cur = {r["case_key"]: r for r in db.rows(conn, "SELECT id, case_key, status, category, amount_cad, first_seen, prev_status, donor FROM recon_case WHERE run_id=?", (run_id,))}
    prev = {r["case_key"]: r for r in db.rows(conn, "SELECT id, case_key, status, category, amount_cad FROM recon_case WHERE run_id=?", (prev_id,))} if prev_id else {}
    now_d = datetime.now(timezone.utc)
    new_exc, resolved, still, changed = [], [], [], []
    for k, c in cur.items():
        p = prev.get(k)
        item = {"case_id": c["id"], "case_key": k, "status": c["status"], "amount_cad": c["amount_cad"], "donor": c["donor"]}
        if c["category"] == "exception":
            if not p or p["category"] != "exception":
                new_exc.append({**item, "open_days": 0})
            else:
                age = (now_d - datetime.fromisoformat(c["first_seen"])).days if c["first_seen"] else 0
                still.append({**item, "open_days": age, "since": (c["first_seen"] or "")[:10]})
        if p and p["category"] != "matched" and c["category"] == "matched":
            resolved.append({**item, "was": p["status"], "how": "now matches"})
        elif p and p["status"] != c["status"] and not (c["category"] == "exception" and p["category"] != "exception"):
            changed.append({**item, "was": p["status"]})
    # Items that disappeared: their records were absorbed into another item (e.g. a deposit finally linked).
    if prev_id:
        gone = [k for k, p in prev.items() if k not in cur and p["category"] != "matched"]
        if gone:
            uid_now = {r["uid"]: r["case_key"] for r in db.rows(conn, "SELECT uid, rc.case_key FROM case_link cl JOIN recon_case rc ON rc.id = cl.case_id WHERE cl.run_id=?", (run_id,))}
            for k in gone:
                uids = [r["uid"] for r in db.rows(conn, "SELECT uid FROM case_link WHERE case_id=?", (prev[k]["id"],))]
                into = next((uid_now[u] for u in uids if u in uid_now), None)
                target = cur.get(into)
                resolved.append({"case_id": target["id"] if target else None, "case_key": k, "status": target["status"] if target else None,
                                 "amount_cad": prev[k]["amount_cad"], "was": prev[k]["status"],
                                 "how": f"linked into {into}" if into else "records no longer present"})
    still.sort(key=lambda x: -x["open_days"])
    return {"run_id": run_id, "prev_run_id": prev_id,
            "counts": {"new_exceptions": len(new_exc), "resolved": len(resolved), "still_open": len(still), "changed": len(changed)},
            "new_exceptions": new_exc[:200], "resolved": resolved[:200], "still_open": still[:200], "changed": changed[:200],
            "aging": _aging(still + new_exc)}  # every open exception, including ones first seen today


def _aging(still: list[dict]) -> list[dict]:
    buckets = [("Today", 0, 0), ("1-2 days", 1, 2), ("3-7 days", 3, 7), ("8-14 days", 8, 14), ("15+ days", 15, 10**6)]
    return [{"bucket": b, "count": sum(1 for x in still if lo <= x["open_days"] <= hi),
             "amount_cad": round(sum(x["amount_cad"] for x in still if lo <= x["open_days"] <= hi), 2)} for b, lo, hi in buckets]


def latest_run(conn) -> Optional[dict]:
    return db.one(conn, "SELECT * FROM run ORDER BY id DESC LIMIT 1")
