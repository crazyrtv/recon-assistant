"""Month-end close and year-end audit: checklist, one-click actions, period lock and evidence packs.

Nothing here posts to the ledger or issues receipts (out of scope by design) - it proves what was
reconciled, who decided what, and what the receipting team must act on.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import zipfile
from datetime import date, timedelta
from pathlib import Path

from . import db, logs, report, service
from .config import ROOT
from .engine.statuses import STATUSES

log = logs.get("close")
ARCHIVE = Path(__import__("os").environ.get("RECON_ARCHIVE", ROOT / "data" / "archive"))


def _period(conn) -> tuple[str, dict]:
    r = db.one(conn, "SELECT * FROM run ORDER BY id DESC LIMIT 1")
    if not r:
        raise ValueError("Run a reconciliation first")
    return r["period_start"][:7], r


def period_bounds(period: str) -> tuple[str, str]:
    y, m = (int(x) for x in period.split("-"))
    end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return f"{period}-01", end.isoformat()


def closed(conn, d: str | None) -> dict | None:
    if not d:
        return None
    return db.one(conn, "SELECT * FROM period_close WHERE period=? AND status='closed'", (d[:7],))


# ------------------------------------------------------------------ checklist

def checklist(conn) -> dict:
    period, r = _period(conn)
    rid = r["id"]
    start, end = period_bounds(period)
    q = lambda sql, *a: conn.execute(sql, (rid, *a)).fetchone()[0]
    pend = lambda route: q("SELECT COUNT(*) FROM recon_case WHERE run_id=? AND route=? AND review_state IN ('pending','rejected')", route)
    st = json.loads(r["stats_json"])
    risky = q("SELECT COUNT(*) FROM recon_case WHERE run_id=? AND review_state='pending' AND flags_json LIKE '%\"severity\": \"high\"%'")
    props = conn.execute("SELECT COUNT(*) FROM proposal WHERE status='open'").fetchone()[0]
    audit_ok = db.verify_audit(conn)["ok"]
    items = [
        {"id": "bank", "label": "Bank statement covers the whole month", "ok": (r["as_of"] or "") >= end,
         "detail": f"Bank data runs to {r['as_of']}; month ends {end}.", "link": "/schedules"},
        {"id": "exceptions", "label": "Every exception decided", "ok": pend("exception") == 0, "count": pend("exception"),
         "detail": "Exceptions still pending or rejected.", "link": "/queue?assignee=all&route=exception"},
        {"id": "signoff", "label": "Every sign-off done", "ok": pend("signoff") == 0, "count": pend("signoff"),
         "detail": "High-value or less certain matches awaiting a person.", "link": "/queue?assignee=all&route=signoff"},
        {"id": "bulk", "label": "One-click matches approved", "ok": pend("bulk") == 0, "count": pend("bulk"),
         "detail": "Low-value matches where every check passed.", "link": "/queue?assignee=all&route=bulk", "action": "approve_bulk"},
        {"id": "bridge", "label": "Every bank dollar explained", "ok": abs(st["bridge"]["unexplained"]) < 0.005,
         "detail": f"Unexplained difference ${st['bridge']['unexplained']:,.2f}.", "link": "/"},
        {"id": "risk", "label": "No unreviewed risk signals", "ok": risky == 0, "count": risky, "detail": "Possible fraud / error items still pending.", "link": "/risk"},
        {"id": "rules", "label": "Rule proposals decided", "ok": props == 0, "count": props, "detail": "Learned rule changes awaiting a manager.", "link": "/rules"},
        {"id": "audit", "label": "Audit trail intact", "ok": audit_ok, "detail": "Hash chain verified." if audit_ok else "Chain broken - investigate.", "link": "/audit"},
    ]
    rec = receipting(conn)
    items.append({"id": "receipts", "label": "Receipting actions handed over", "ok": True, "info": True, "count": len(rec),
                  "detail": f"{len(rec)} gift(s) need a receipt voided, re-issued or held - list in the close pack.", "link": "/close"})
    c = db.one(conn, "SELECT * FROM period_close WHERE period=?", (period,))
    done = sum(1 for i in items if i["ok"])
    return {"period": period, "start": start, "end": end, "run_id": rid, "items": items, "ready": all(i["ok"] for i in items),
            "done": done, "total": len(items), "close": c}


def approve_all_bulk(conn, by: str) -> dict:
    period, r = _period(conn)
    ids = [x["id"] for x in db.rows(conn, "SELECT id FROM recon_case WHERE run_id=? AND route='bulk' AND review_state='pending'", (r["id"],))]
    res = service.bulk_accept(conn, ids, by, "Month-end: approved all low-value matches where every check passed")
    log.info("one-click approval of %d bulk items by %s", res["accepted"], by)
    return res


# ------------------------------------------------------------------ lock / unlock

def close_period(conn, by: str, note: str, force_reason: str | None = None) -> dict:
    if service.ROLE.get(by) != "approver":
        raise PermissionError("Only a Finance Manager / Director can close a month")
    ck = checklist(conn)
    if ck["close"] and ck["close"]["status"] == "closed":
        raise ValueError(f"{ck['period']} is already closed")
    if not ck["ready"] and not (force_reason or "").strip():
        missing = ", ".join(i["label"] for i in ck["items"] if not i["ok"])
        raise ValueError(f"Not ready to close: {missing}. Give a reason to close anyway.")
    pack = close_pack(conn, by)
    sha = hashlib.sha256(pack).hexdigest()
    folder = ARCHIVE / conn.workspace
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"close_{ck['period']}.zip").write_bytes(pack)
    conn.execute("""INSERT INTO period_close(period, status, closed_by, closed_at, run_id, note, checklist_json, pack_sha256)
                    VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(period) DO UPDATE SET status=excluded.status, closed_by=excluded.closed_by,
                    closed_at=excluded.closed_at, run_id=excluded.run_id, note=excluded.note, checklist_json=excluded.checklist_json,
                    pack_sha256=excluded.pack_sha256""",
                 (ck["period"], "closed", by, db.now(), ck["run_id"], note + (f" | closed with open items: {force_reason}" if force_reason else ""),
                  json.dumps(ck["items"]), sha))
    db.audit(conn, by, "period.closed", ck["period"], {"run": ck["run_id"], "pack_sha256": sha, "ready": ck["ready"], "note": note, "force_reason": force_reason})
    conn.commit()
    log.info("period %s closed by %s (pack sha256 %s)", ck["period"], by, sha[:12])
    return {"period": ck["period"], "pack_sha256": sha}


def reopen(conn, period: str, by: str, reason: str) -> dict:
    if service.ROLE.get(by) != "approver":
        raise PermissionError("Only a Finance Manager / Director can reopen a month")
    if not (reason or "").strip():
        raise ValueError("A reason is required to reopen a closed month")
    conn.execute("UPDATE period_close SET status='open', reopened_by=?, reopened_at=?, reopen_reason=? WHERE period=?", (by, db.now(), reason, period))
    db.audit(conn, by, "period.reopened", period, {"reason": reason})
    conn.commit()
    return {"period": period, "status": "open"}


# ------------------------------------------------------------------ registers

RECEIPT_ACTION = {
    "REFUND": None, "CHARGEBACK": "Void the receipt (money taken back)", "PAD_RETURN": "Do not issue / void (debit returned)",
    "MISSING_DONATION": "Hold - no donor record yet", "MISSING_PROCESSOR": "Hold - payment not confirmed",
    "AMOUNT_MISMATCH": "Re-issue for the amount actually charged", "DOUBLE_CHARGE": "Check before receipting both gifts",
    "DUPLICATE": "Make sure only one receipt is issued", "FX": "Receipt in CAD at the day's rate", "UNUSUAL": "Hold - possible fraud",
}


def receipting(conn) -> list[dict]:
    """Gifts whose tax receipt must be voided, re-issued or held. A hand-over list - this tool does not issue receipts."""
    period, r = _period(conn)
    out = []
    for c in db.rows(conn, "SELECT id, case_key, status, amount, currency, amount_cad, donor, channel, money_json, flags_json FROM recon_case WHERE run_id=?", (r["id"],)):
        m, flags = json.loads(c["money_json"] or "{}"), {f["code"] for f in json.loads(c["flags_json"] or "[]")}
        if "external_receipt" in flags:
            continue  # CanadaHelps issues its own receipts
        act = RECEIPT_ACTION.get(c["status"], "")
        if c["status"] == "REFUND":
            gross, ref = m.get("gross") or 0, -(m.get("refunds") or 0)
            act = "Void the receipt (fully refunded)" if gross and abs(gross - ref) < 0.01 else f"Re-issue for ${gross - ref:,.2f} (partly refunded)"
        if "card_testing" in flags or "quick_large_refund" in flags:
            act = act or "Hold - possible fraud"
        if act:
            out.append({"case_id": c["id"], "item": c["case_key"], "donor": c["donor"], "amount": c["amount"], "currency": c["currency"],
                        "status": STATUSES[c["status"]]["label"], "action": act})
    return out


def approvals_register(conn, start: str | None = None, end: str | None = None) -> list[dict]:
    where, args = "", []
    if start:
        where, args = "WHERE substr(r.at,1,10) >= ? AND substr(r.at,1,10) <= ?", [start, end or "9999-12-31"]
    out = []
    for r in db.rows(conn, f"""SELECT r.*, rc.amount_cad, rc.currency, rc.donor FROM review r LEFT JOIN recon_case rc ON rc.id = r.case_id
                               {where} ORDER BY r.id""", tuple(args)):
        ev = json.loads(r.get("evidence_json") or "{}")
        fails = [c["label"] for c in ev.get("checks", []) if c.get("result") in ("fail", "warn")]
        out.append({"when": r["at"], "item": r["case_key"], "decision": r["action"], "suggested": STATUSES.get(r["original_status"], {}).get("label"),
                    "final": STATUSES.get(r["final_status"] or "", {}).get("label", "needs investigation"), "by": r["reviewer"], "role": r["role"],
                    "basis": r["basis"], "reason": r["reason"], "confidence_at_decision": ev.get("confidence"), "open_checks_at_decision": "; ".join(fails),
                    "records": len(ev.get("records", [])), "amount_cad": r["amount_cad"], "taught_rules": bool(r["teach"]),
                    "evidence_fingerprint": r["fingerprint"], "audit_hash": r.get("audit_hash")})
    return out


def audit_sample(conn, n: int = 25, method: str = "stratified", seed: int | None = None) -> list[dict]:
    """Pick items for an auditor to test: random, by value, or stratified across outcomes (default)."""
    period, r = _period(conn)
    cases = db.rows(conn, "SELECT * FROM recon_case WHERE run_id=?", (r["id"],))
    rng = random.Random(seed if seed is not None else int(hashlib.sha256(f"{conn.workspace}{period}".encode()).hexdigest()[:8], 16))
    if method == "value":
        pick = sorted(cases, key=lambda c: -(c["amount_cad"] or 0))[:n]
    elif method == "random":
        pick = rng.sample(cases, min(n, len(cases)))
    else:
        by = {}
        for c in cases:
            by.setdefault(c["status"], []).append(c)
        pick = []
        while len(pick) < min(n, len(cases)):
            for k in sorted(by):
                if by[k] and len(pick) < n:
                    pick.append(by[k].pop(rng.randrange(len(by[k]))))
    out = []
    for c in pick:
        links = db.rows(conn, "SELECT cl.uid, cl.source, cl.role, s.file_name, s.sheet, s.row_number FROM case_link cl "
                              "LEFT JOIN source_row s ON s.uid = cl.uid WHERE cl.case_id=?", (c["id"],))
        out.append({"item": c["case_key"], "outcome": STATUSES[c["status"]]["label"], "amount_cad": c["amount_cad"], "confidence": c["confidence"],
                    "review": c["review_state"], "reviewed_by": c["reviewed_by"], "explanation": c["explanation"],
                    "evidence": "; ".join(f"{l['source']}:{l['uid'].split(':', 1)[1]} ({l['file_name']} / {l['sheet']} row {l['row_number']})" for l in links)})
    return out


# ------------------------------------------------------------------ packs

def _csv(rows: list[dict]) -> bytes:
    if not rows:
        return b"(none)\n"
    bio = io.StringIO()
    w = csv.DictWriter(bio, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    return bio.getvalue().encode()


def _zip(files: dict[str, bytes], meta: dict) -> bytes:
    manifest = {**meta, "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
    return bio.getvalue()


def close_pack(conn, by: str) -> bytes:
    """Everything a Finance Manager or auditor needs for the month, in one zip (with a SHA-256 manifest)."""
    ck = checklist(conn)
    start, end = ck["start"], ck["end"]
    audit_rows = [{"at": a["at"], "actor": a["actor"], "event": a["event"], "entity": a["entity"], "detail": a["detail_json"], "hash": a["hash"],
                   "prev_hash": a["prev_hash"]} for a in db.rows(conn, "SELECT * FROM audit ORDER BY id")]
    rules = db.rows(conn, "SELECT version, created_at, created_by, approved_by, note, params_json FROM ruleset ORDER BY version")
    runs = db.rows(conn, "SELECT id, started_at, trigger, triggered_by, ruleset_version, as_of, duration_ms FROM run ORDER BY id")
    files = {
        "1_visual_report.html": report.build(conn).encode(),
        "2_evidence_pack.xlsx": service.export_xlsx(conn),
        "3_approvals_register.csv": _csv(approvals_register(conn, start, end)),
        "4_receipting_actions.csv": _csv(receipting(conn)),
        "5_close_checklist.json": json.dumps(ck, indent=1, default=str).encode(),
        "6_audit_trail.csv": _csv(audit_rows),
        "7_audit_integrity.json": json.dumps(db.verify_audit(conn), indent=1).encode(),
        "8_rule_set_history.json": json.dumps(rules, indent=1).encode(),
        "9_run_history.csv": _csv(runs),
    }
    return _zip(files, {"kind": "month-end close pack", "workspace": conn.workspace, "period": ck["period"], "generated_by": by, "generated_at": db.now()})


def year_pack(conn, year: str, by: str) -> bytes:
    """Year-end auditor pack: every month's archived close pack, the year's approvals register, rule history, audit trail and a test sample."""
    files: dict[str, bytes] = {}
    folder = ARCHIVE / conn.workspace
    for p in sorted(folder.glob(f"close_{year}-*.zip")) if folder.exists() else []:
        files[f"monthly_close_packs/{p.name}"] = p.read_bytes()
    files["approvals_register_year.csv"] = _csv(approvals_register(conn, f"{year}-01-01", f"{year}-12-31"))
    files["period_closes.csv"] = _csv(db.rows(conn, "SELECT period, status, closed_by, closed_at, run_id, note, pack_sha256, reopened_by, reopened_at, reopen_reason FROM period_close ORDER BY period"))
    files["rule_set_history.json"] = json.dumps(db.rows(conn, "SELECT version, created_at, created_by, approved_by, note, params_json FROM ruleset ORDER BY version"), indent=1).encode()
    files["audit_trail.csv"] = _csv([{"at": a["at"], "actor": a["actor"], "event": a["event"], "entity": a["entity"], "detail": a["detail_json"],
                                      "hash": a["hash"]} for a in db.rows(conn, "SELECT * FROM audit ORDER BY id")])
    files["audit_integrity.json"] = json.dumps(db.verify_audit(conn), indent=1).encode()
    files["audit_sample_25.csv"] = _csv(audit_sample(conn, 25))
    files["latest_visual_report.html"] = report.build(conn).encode()
    return _zip(files, {"kind": "year-end auditor pack", "workspace": conn.workspace, "year": year, "generated_by": by, "generated_at": db.now()})
