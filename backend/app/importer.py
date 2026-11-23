"""Import exports (xlsx workbooks or csv files) into the workspace.

* Sheet / file type is detected from its headers (no fixed file names).
* Every original row is stored verbatim with file, sheet and row number.
* Re-importing the same or an overlapping export never duplicates records:
  a row is identified by its content + how many times that exact content has
  appeared earlier in the same file. Genuine repeated rows *inside* one export
  are kept (and later flagged as duplicates), re-imports are skipped.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import openpyxl

from . import db, logs

log = logs.get("import")

FIELD_ALIASES = {
    "donation": {
        "nid": ["giftid", "donationid", "gift", "id"],
        "date": ["date", "giftdate", "donationdate"],
        "donor": ["donor", "donorname", "constituent", "name"],
        "amount": ["amount", "giftamount"],
        "currency": ["currency", "ccy"],
        "channel": ["channel", "source", "platform"],
        "payment_ref": ["paymentref", "reference", "paymentreference", "ref"],
    },
    "processor": {
        "nid": ["stripeid", "txnid", "transactionid", "chargeid", "id"],
        "processor": ["processor"],
        "date": ["date", "created"],
        "gross": ["gross", "amount"],
        "fee": ["fee", "fees"],
        "net": ["net"],
        "currency": ["currency", "ccy"],
        "payment_ref": ["paymentref", "reference", "ref", "description"],
        "type": ["type", "txntype"],
        "payout_id": ["payoutid", "payout", "disbursementid", "batchid"],
    },
    "bank": {
        "nid": ["depositid", "banktxnid", "transactionid", "id"],
        "date": ["date", "postingdate", "valuedate"],
        "amount": ["amount"],
        "currency": ["currency", "ccy"],
        "payment_ref": ["paymentref", "reference", "ref"],
        "description": ["description", "memo", "narrative", "details"],
        "payout_id": ["payoutid", "payout", "batchid"],
    },
    "gl": {
        "nid": ["journalid", "entryid", "jeid", "id"],
        "date": ["date", "postingdate"],
        "account": ["account", "glaccount"],
        "amount": ["amount"],
        "currency": ["currency", "ccy"],
        "payment_ref": ["paymentref", "reference", "ref"],
        "payout_id": ["payoutid", "payout", "batchid"],
    },
    "payout": {
        "nid": ["payoutid"], "date": ["date"], "amount": ["amount"], "currency": ["currency"],
        "source_currency": ["sourcecurrency"], "source_net": ["sourcenet"], "fx_rate_id": ["fxrateid"],
        "applied_rate": ["appliedrate"], "conversion_fee": ["conversionfee"], "rate_date": ["ratedate"],
    },
    "payout_item": {
        "nid": ["itemid"], "payout_id": ["payoutid"], "stripe_id": ["stripeid", "chargeid", "txnid"], "net": ["net"], "currency": ["currency"],
    },
    "fx_evidence": {
        "nid": ["fxrateid"], "from_ccy": ["fromcurrency"], "to_ccy": ["tocurrency"], "rate": ["rate"], "rate_date": ["ratedate"],
        "valid_from": ["validfrom"], "valid_to": ["validto"], "approved": ["approved"], "evidence_ref": ["evidenceref"],
    },
    "answer_key": {
        "donation_id": ["donationid", "giftid"],
        "status": ["status"],
        "status_code": ["statuscode"],
        "scenario": ["scenario"],
        "expected_processor_ids": ["expectedstripeid", "expectedprocessorids", "expectedprocessorid"],
        "expected_deposit_ids": ["expecteddepositid", "expecteddepositids"],
        "expected_gl_ids": ["expectedglids"],
        "note": ["reviewernote", "note"],
    },
    "fx": {
        "date": ["date"],
        "currency": ["currency"],
        "rate": ["ratetocad", "rate", "cadrate"],
    },
}

# Columns whose presence identifies a source type.
SIGNATURES = {
    "payout_item": {"itemid", "payoutid"},
    "payout": {"payoutid", "sourcenet"},
    "fx_evidence": {"fxrateid", "fromcurrency", "tocurrency"},
    "answer_key": {"scenario", "status"},
    "gl": {"journalid", "account"},
    "processor": {"gross", "net"},
    "fx": {"ratetocad"},
    "donation": {"donor"},
    "bank": {"depositid"},
}
PREFIX = {"donation": "gift", "processor": "proc", "bank": "bank", "gl": "gl", "payout": "po", "payout_item": "poi", "fx_evidence": "fxe"}
TABLES = {"donation": "donation", "processor": "processor_txn", "bank": "bank_txn", "gl": "gl_entry",
          "payout": "payout", "payout_item": "payout_item", "fx_evidence": "fx_evidence"}
COLUMNS = {
    "donation": ["nid", "date", "donor", "amount", "currency", "channel", "payment_ref"],
    "processor": ["nid", "processor", "date", "gross", "fee", "net", "currency", "payment_ref", "type", "payout_id"],
    "bank": ["nid", "date", "amount", "currency", "payment_ref", "description", "payout_id"],
    "gl": ["nid", "date", "account", "amount", "currency", "payment_ref", "payout_id"],
    "payout": ["nid", "date", "amount", "currency", "source_currency", "source_net", "fx_rate_id", "applied_rate", "conversion_fee", "rate_date"],
    "payout_item": ["nid", "payout_id", "stripe_id", "net", "currency"],
    "fx_evidence": ["nid", "from_ccy", "to_ccy", "rate", "rate_date", "valid_from", "valid_to", "approved", "evidence_ref"],
}


def _key(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


def detect_type(headers: list[str]) -> str | None:
    hs = {_key(h) for h in headers}
    for t, sig in SIGNATURES.items():
        if sig <= hs:
            return t
    if {"amount", "date"} <= hs and ("description" in hs or "memo" in hs):
        return "bank"
    if "rate" in hs and "currency" in hs:
        return "fx"
    return None


def _map_headers(stype: str, headers: list[str]) -> dict[str, int]:
    keys = [_key(h) for h in headers]
    out = {}
    for field, aliases in FIELD_ALIASES[stype].items():
        for a in aliases:
            if a in keys:
                out[field] = keys.index(a)
                break
    return out


def parse_date(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (int, float)) and 20000 < v < 80000:  # Excel serial
        return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
    s = str(v).strip().split("T")[0].split(" ")[0]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_amount(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).replace(",", "").replace("$", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = round(float(s), 2)
    except ValueError:
        return None
    return -x if neg else x


def _clean(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, str):
        return v.strip()
    return v


def read_tables(path: Path, content: bytes | None = None) -> list[tuple[str, list[str], list[list]]]:
    """Return [(sheet_name, headers, rows)] for an xlsx or csv file."""
    name = path.name
    data = content if content is not None else path.read_bytes()
    if name.lower().endswith((".xlsx", ".xlsm")):
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        out = []
        for ws in wb.worksheets:
            it = ws.iter_rows(values_only=True)
            try:
                headers = [str(h).strip() if h is not None else "" for h in next(it)]
            except StopIteration:
                continue
            body = []
            for r in it:
                vals = [_clean(x) for x in r]
                if all(x in (None, "") for x in vals):
                    break  # stop at first blank row (legends below tables)
                body.append(vals)
            out.append((ws.title, headers, body))
        return out
    if name.lower().endswith(".csv"):
        text = data.decode("utf-8-sig")
        rdr = list(csv.reader(io.StringIO(text)))
        if not rdr:
            return []
        headers = [h.strip() for h in rdr[0]]
        body = []
        for r in rdr[1:]:
            if all(not x.strip() for x in r):
                break
            body.append([x.strip() for x in r])
        return [(path.stem, headers, body)]
    raise ValueError(f"Unsupported file type: {name}")


def _canonical(stype: str, rec: dict) -> dict:
    nid = str(rec.get("nid") or "").strip()
    out: dict = {"nid": nid}
    bad: dict = {}

    def d(f):  # a date; a value that is present but not a real date is kept and flagged, never silently dropped
        v = parse_date(rec.get(f))
        if v is None and rec.get(f) not in (None, ""):
            bad[f] = str(rec.get(f))
        return v

    def a(f, parser=None):  # an amount (or a rate, with its full precision)
        v = (parser or parse_amount)(rec.get(f))
        if v is None and rec.get(f) not in (None, ""):
            bad[f] = str(rec.get(f))
        return v

    txt = lambda f, default="": str(rec.get(f) if rec.get(f) is not None else default).strip()
    ccy = lambda f: txt(f, "CAD").upper() or "CAD"
    if stype == "donation":
        out.update(date=d("date"), donor=(rec.get("donor") or "").strip() if isinstance(rec.get("donor"), str) else rec.get("donor"),
                   amount=a("amount"), currency=ccy("currency"), channel=txt("channel"), payment_ref=txt("payment_ref"))
    elif stype == "processor":
        out.update(processor=txt("processor"), date=d("date"), gross=a("gross"), fee=a("fee") or 0.0, net=a("net"), currency=ccy("currency"),
                   payment_ref=txt("payment_ref"), type=txt("type", "Charge").title() or "Charge", payout_id=txt("payout_id"))
        if out["net"] is None and out["gross"] is not None and "net" not in bad:
            out["net"] = round(out["gross"] - out["fee"], 2)
    elif stype == "bank":
        out.update(date=d("date"), amount=a("amount"), currency=ccy("currency"), payment_ref=txt("payment_ref"), description=txt("description"))
    elif stype == "gl":
        out.update(date=d("date"), account=txt("account"), amount=a("amount"), currency=ccy("currency"), payment_ref=txt("payment_ref"))
    elif stype == "payout":
        out.update(date=d("date"), amount=a("amount"), currency=ccy("currency"), source_currency=txt("source_currency").upper() or None,
                   source_net=a("source_net"), fx_rate_id=txt("fx_rate_id"), applied_rate=a("applied_rate", parse_amount_rate),
                   conversion_fee=a("conversion_fee") or 0.0, rate_date=d("rate_date"))
    elif stype == "payout_item":
        out.update(payout_id=txt("payout_id"), stripe_id=txt("stripe_id"), net=a("net"), currency=ccy("currency"))
    elif stype == "fx_evidence":
        out.update(from_ccy=txt("from_ccy").upper(), to_ccy=txt("to_ccy").upper(), rate=a("rate", parse_amount_rate), rate_date=d("rate_date"),
                   valid_from=d("valid_from"), valid_to=d("valid_to"),
                   approved=1 if txt("approved").lower() in ("true", "yes", "y", "1", "approved") else 0, evidence_ref=txt("evidence_ref"))
    if stype in ("bank", "gl") and txt("payout_id"):
        out["payout_id"] = txt("payout_id")   # only when present, so older files keep their fingerprints
    if bad:
        out["bad"] = bad
    return out


def _processor_from_headers(headers: list[str], sheet: str) -> str:
    keys = {_key(h) for h in headers}
    if "stripeid" in keys or "stripe" in sheet.lower():
        return "Stripe"
    return ""


def import_table(conn, file_name: str, sheet: str, headers: list[str], body: list[list],
                 file_sha: str, actor: str, forced_type: str | None = None) -> dict:
    stype = forced_type or detect_type(headers)
    if not stype:
        return {"sheet": sheet, "type": None, "skipped": True, "reason": "unrecognised headers", "headers": headers}
    cols = _map_headers(stype, headers)

    def rec_of(r):
        return {f: (r[i] if i < len(r) else None) for f, i in cols.items()}

    if stype == "answer_key":
        conn.execute("DELETE FROM answer_key")
        n = 0
        for r in body:
            rec = rec_of(r)
            if not any(rec.get(k) for k in ("status", "status_code")):
                continue
            conn.execute(
                "INSERT INTO answer_key(donation_id,status,status_code,scenario,expected_processor_ids,expected_deposit_ids,expected_gl_ids,note) VALUES (?,?,?,?,?,?,?,?)",
                tuple(str(rec.get(k) or "").strip() for k in ("donation_id", "status", "status_code", "scenario",
                                                               "expected_processor_ids", "expected_deposit_ids", "expected_gl_ids", "note")))
            n += 1
        db.audit(conn, actor, "import.answer_key", file_name, {"sheet": sheet, "rows": n})
        return {"sheet": sheet, "type": stype, "rows_total": n, "rows_new": n, "rows_already_seen": 0}

    if stype == "fx":
        n = 0
        for r in body:
            rec = rec_of(r)
            d, c, rate = parse_date(rec.get("date")), str(rec.get("currency") or "").upper(), parse_amount_rate(rec.get("rate"))
            if d and c and rate:
                conn.execute("INSERT INTO fx_rate(date,currency,rate,source) VALUES (?,?,?,?) ON CONFLICT(date, currency) DO UPDATE SET rate=excluded.rate, source=excluded.source", (d, c, rate, file_name))
                n += 1
        db.audit(conn, actor, "import.fx", file_name, {"sheet": sheet, "rows": n})
        return {"sheet": sheet, "type": stype, "rows_total": n, "rows_new": n, "rows_already_seen": 0}

    default_proc = _processor_from_headers(headers, sheet) if stype == "processor" else ""
    cur = conn.execute(
        "INSERT INTO import_batch(source_type,file_name,sheet,file_sha256,imported_at,imported_by,rows_total,rows_new,rows_already_seen) VALUES (?,?,?,?,?,?,?,?,?)",
        (stype, file_name, sheet, file_sha, db.now(), actor, len(body), 0, 0))
    batch_id = cur.lastrowid
    content_seen: dict[str, int] = {}
    nid_seen: dict[str, int] = {}
    new = seen = updated = 0
    for i, r in enumerate(body, start=2):  # row 1 = headers
        raw = {headers[j] or f"col{j+1}": r[j] for j in range(min(len(headers), len(r)))}
        canon = _canonical(stype, rec_of(r))
        if stype == "processor" and not canon.get("processor"):
            canon["processor"] = default_proc or "Unknown"
        ckey = json.dumps(canon, sort_keys=True, default=str)
        content_seen[ckey] = content_seen.get(ckey, 0) + 1
        row_hash = hashlib.sha256(f"{stype}|{ckey}|{content_seen[ckey]}".encode()).hexdigest()
        if conn.execute("SELECT 1 FROM source_row WHERE source_type=? AND row_hash=?", (stype, row_hash)).fetchone():
            seen += 1
            continue
        nid = canon["nid"] or row_hash[:10]
        table = TABLES[stype]
        # A later export may carry a corrected version of a row we already have (daily cumulative files).
        earlier = conn.execute(f"""SELECT t.uid, s.content FROM {table} t JOIN source_row s ON s.id = t.source_row_id
                                   WHERE t.nid = ? AND t.active = 1 AND s.batch_id != ?""", (nid, batch_id)).fetchall() if canon["nid"] else []
        replaces = [r["uid"] for r in earlier] if earlier and not any(r["content"] == ckey for r in earlier) else []
        nid_seen[nid] = nid_seen.get(nid, 0) + 1
        occ = nid_seen[nid]
        uid = f"{PREFIX[stype]}:{nid}#{occ}"
        while conn.execute(f"SELECT 1 FROM {table} WHERE uid=?", (uid,)).fetchone():
            occ += 1
            uid = f"{PREFIX[stype]}:{nid}#{occ}"
        nid_seen[nid] = occ
        sr = conn.execute(
            "INSERT INTO source_row(batch_id,source_type,uid,row_hash,row_number,file_name,sheet,raw_json,content) VALUES (?,?,?,?,?,?,?,?,?)",
            (batch_id, stype, uid, row_hash, i, file_name, sheet, json.dumps(raw, default=str), ckey))
        sid = sr.lastrowid
        tcols = COLUMNS[stype]
        vals = [nid if c == "nid" else canon.get(c) for c in tcols]
        conn.execute(f"INSERT INTO {table}(source_row_id,uid,{','.join(tcols)},bad_json) VALUES (?,?,{','.join('?' * len(tcols))},?)",
                     (sid, uid, *vals, json.dumps(canon["bad"]) if canon.get("bad") else None))
        for old in replaces:
            conn.execute(f"UPDATE {table} SET active=0, superseded_by=? WHERE uid=?", (uid, old))
            updated += 1
        new += 1
    conn.execute("UPDATE import_batch SET rows_new=?, rows_already_seen=? WHERE id=?", (new, seen, batch_id))
    db.audit(conn, actor, "import.rows", file_name, {"sheet": sheet, "type": stype, "new": new, "already_seen": seen,
                                                      "updated": updated, "sha256": file_sha})
    log.info("%s / %s -> %s: %d rows, %d new, %d already imported, %d corrected", file_name, sheet, stype, len(body), new, seen, updated)
    return {"sheet": sheet, "type": stype, "rows_total": len(body), "rows_new": new, "rows_already_seen": seen,
            "rows_updated": updated, "batch_id": batch_id}


def parse_amount_rate(v) -> float | None:
    if v in (None, ""):
        return None
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return None


def import_file(conn, path: Path, actor: str = "system", content: bytes | None = None,
                forced_types: dict[str, str] | None = None) -> dict:
    data = content if content is not None else path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    results = []
    for sheet, headers, body in read_tables(path, data):
        results.append(import_table(conn, path.name, sheet, headers, body, sha, actor,
                                    (forced_types or {}).get(sheet)))
    conn.commit()
    return {"file": path.name, "sha256": sha, "sheets": results}


def import_paths(conn, paths: Iterable[Path], actor: str = "system") -> list[dict]:
    return [import_file(conn, Path(p), actor) for p in paths]
