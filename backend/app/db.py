"""SQLite storage. One database file per workspace (e.g. 'sample', 'synthetic').

Source rows are stored verbatim and never modified (raw_json); canonical tables
point back to them so every result can be traced to file / sheet / row.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import storage
from .config import ROOT

WS_DIR = Path(os.environ.get("RECON_WORKSPACES", ROOT / "data" / "workspaces"))

SCHEMA = """

CREATE TABLE IF NOT EXISTS import_batch(
  id INTEGER PRIMARY KEY, source_type TEXT, file_name TEXT, sheet TEXT, file_sha256 TEXT,
  imported_at TEXT, imported_by TEXT, rows_total INT, rows_new INT, rows_already_seen INT);

CREATE TABLE IF NOT EXISTS source_row(
  id INTEGER PRIMARY KEY, batch_id INT REFERENCES import_batch(id), source_type TEXT,
  uid TEXT, row_hash TEXT, row_number INT, file_name TEXT, sheet TEXT, raw_json TEXT,
  UNIQUE(source_type, row_hash));

CREATE TABLE IF NOT EXISTS donation(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, date TEXT, donor TEXT, amount REAL, currency TEXT, channel TEXT, payment_ref TEXT);

CREATE TABLE IF NOT EXISTS processor_txn(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, processor TEXT, date TEXT, gross REAL, fee REAL, net REAL, currency TEXT,
  payment_ref TEXT, type TEXT, payout_id TEXT);

CREATE TABLE IF NOT EXISTS bank_txn(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, date TEXT, amount REAL, currency TEXT, payment_ref TEXT, description TEXT);

CREATE TABLE IF NOT EXISTS gl_entry(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, date TEXT, account TEXT, amount REAL, currency TEXT, payment_ref TEXT);

CREATE TABLE IF NOT EXISTS payout(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, date TEXT, amount REAL, currency TEXT, source_currency TEXT, source_net REAL, fx_rate_id TEXT,
  applied_rate REAL, conversion_fee REAL, rate_date TEXT, bad_json TEXT, active INT DEFAULT 1, superseded_by TEXT);

CREATE TABLE IF NOT EXISTS payout_item(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, payout_id TEXT, stripe_id TEXT, net REAL, currency TEXT, bad_json TEXT, active INT DEFAULT 1, superseded_by TEXT);

CREATE TABLE IF NOT EXISTS fx_evidence(
  id INTEGER PRIMARY KEY, source_row_id INT UNIQUE REFERENCES source_row(id), uid TEXT UNIQUE,
  nid TEXT, from_ccy TEXT, to_ccy TEXT, rate REAL, rate_date TEXT, valid_from TEXT, valid_to TEXT, approved INT,
  evidence_ref TEXT, bad_json TEXT, active INT DEFAULT 1, superseded_by TEXT);

CREATE TABLE IF NOT EXISTS fx_rate(
  date TEXT, currency TEXT, rate REAL, source TEXT, PRIMARY KEY(date, currency));

CREATE TABLE IF NOT EXISTS answer_key(
  id INTEGER PRIMARY KEY, donation_id TEXT, status TEXT, status_code TEXT, scenario TEXT,
  expected_processor_ids TEXT, expected_deposit_ids TEXT, expected_gl_ids TEXT, note TEXT);

CREATE TABLE IF NOT EXISTS ruleset(
  version INTEGER PRIMARY KEY, created_at TEXT, created_by TEXT, approved_by TEXT,
  parent INT, params_json TEXT, note TEXT, active INT DEFAULT 0, proposal_id INT);

CREATE TABLE IF NOT EXISTS run(
  id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, ruleset_version INT,
  period_start TEXT, period_end TEXT, triggered_by TEXT, stats_json TEXT, duration_ms INT);

CREATE TABLE IF NOT EXISTS recon_case(
  id INTEGER PRIMARY KEY, run_id INT REFERENCES run(id), case_key TEXT, status TEXT,
  category TEXT, route TEXT, confidence REAL, confidence_json TEXT, flags_json TEXT,
  checks_json TEXT, explanation TEXT, amount REAL, currency TEXT, amount_cad REAL,
  primary_date TEXT, ref TEXT, channel TEXT, donor TEXT, link_method TEXT, fingerprint TEXT,
  candidates_json TEXT, ai_json TEXT, money_json TEXT, review_state TEXT DEFAULT 'pending',
  final_status TEXT, reviewed_by TEXT, reviewed_at TEXT, review_note TEXT);
CREATE INDEX IF NOT EXISTS ix_case_run ON recon_case(run_id, status);
CREATE INDEX IF NOT EXISTS ix_case_key ON recon_case(case_key);

CREATE TABLE IF NOT EXISTS case_link(
  id INTEGER PRIMARY KEY, run_id INT, case_id INT REFERENCES recon_case(id), uid TEXT,
  source TEXT, role TEXT, method TEXT, score REAL, allocated REAL);
CREATE INDEX IF NOT EXISTS ix_link_case ON case_link(case_id);
CREATE INDEX IF NOT EXISTS ix_link_uid ON case_link(run_id, uid);

CREATE TABLE IF NOT EXISTS review(
  id INTEGER PRIMARY KEY, at TEXT, run_id INT, case_id INT, case_key TEXT, fingerprint TEXT,
  action TEXT, original_status TEXT, final_status TEXT, reason TEXT, reviewer TEXT, role TEXT,
  teach INT, basis TEXT, link_changes_json TEXT, review_seconds REAL, evidence_json TEXT);
CREATE INDEX IF NOT EXISTS ix_review_key ON review(case_key);

CREATE TABLE IF NOT EXISTS link_memory(
  id INTEGER PRIMARY KEY, uid TEXT, case_key TEXT, action TEXT, created_by TEXT,
  created_at TEXT, review_id INT, active INT DEFAULT 1);

CREATE TABLE IF NOT EXISTS rule_stat(
  status TEXT PRIMARY KEY, accepted INT DEFAULT 0, corrected INT DEFAULT 0, rejected INT DEFAULT 0);

CREATE TABLE IF NOT EXISTS proposal(
  id INTEGER PRIMARY KEY, created_at TEXT, kind TEXT, title TEXT, description TEXT,
  patch_json TEXT, evidence_json TEXT, support INT, source TEXT, status TEXT DEFAULT 'open',
  backtest_json TEXT, decided_by TEXT, decided_at TEXT, decision_note TEXT, signature TEXT UNIQUE, created_by TEXT);

CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, at TEXT, actor TEXT, event TEXT, entity TEXT, detail_json TEXT,
  prev_hash TEXT, hash TEXT);

CREATE TABLE IF NOT EXISTS setting(key TEXT PRIMARY KEY, value_json TEXT);

CREATE TABLE IF NOT EXISTS schedule(
  id INTEGER PRIMARY KEY, name TEXT, kind TEXT, every_hours REAL, at_time TEXT, days TEXT,
  enabled INT DEFAULT 1, import_inbox INT DEFAULT 1, created_by TEXT, created_at TEXT,
  last_run_at TEXT, last_status TEXT, next_run_at TEXT);

CREATE TABLE IF NOT EXISTS assignment(
  case_key TEXT PRIMARY KEY, assignee TEXT, assigned_by TEXT, assigned_at TEXT);

CREATE TABLE IF NOT EXISTS viewer(person TEXT, case_key TEXT, at TEXT, PRIMARY KEY(person, case_key));

CREATE TABLE IF NOT EXISTS period_close(
  id INTEGER PRIMARY KEY, period TEXT UNIQUE, status TEXT, closed_by TEXT, closed_at TEXT, run_id INT, note TEXT,
  checklist_json TEXT, pack_sha256 TEXT, reopened_by TEXT, reopened_at TEXT, reopen_reason TEXT);

CREATE TABLE IF NOT EXISTS digest(run_id INTEGER PRIMARY KEY, json TEXT);
"""

# Columns added after the first release; applied idempotently to existing workspaces.
MIGRATIONS = {
    "source_row": [("content", "TEXT")],
    "donation": [("active", "INT DEFAULT 1"), ("superseded_by", "TEXT"), ("bad_json", "TEXT")],
    "processor_txn": [("active", "INT DEFAULT 1"), ("superseded_by", "TEXT"), ("bad_json", "TEXT")],
    "bank_txn": [("active", "INT DEFAULT 1"), ("superseded_by", "TEXT"), ("payout_id", "TEXT"), ("bad_json", "TEXT")],
    "gl_entry": [("active", "INT DEFAULT 1"), ("superseded_by", "TEXT"), ("payout_id", "TEXT"), ("bad_json", "TEXT")],
    "run": [("trigger", "TEXT"), ("as_of", "TEXT")],
    "recon_case": [("first_seen", "TEXT"), ("prev_status", "TEXT"), ("assignee", "TEXT"), ("band", "TEXT"), ("guidance_json", "TEXT")],
    "review": [("audit_hash", "TEXT")],
}


def migrate(conn) -> None:
    for table, cols in MIGRATIONS.items():
        have = conn.columns(table)
        for name, decl in cols:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_case_assignee ON recon_case(run_id, assignee)")


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def safe_ws(name: str) -> str:
    return storage.Backend.check(name)


def ws_path(name: str) -> Path:
    """SQLite only (tests / scripts): the file behind a workspace."""
    return WS_DIR / f"{safe_ws(name)}.db"


def exists(name: str) -> bool:
    return storage.backend().exists(safe_ws(name))


def list_workspaces() -> list[str]:
    return storage.backend().list()


def connect(name: str, create: bool = False):
    """Open a workspace on whichever database DATABASE_URL points to, creating / migrating its tables."""
    conn = storage.backend().connect(safe_ws(name), create=create)
    conn.executescript(SCHEMA)
    migrate(conn)
    conn.commit()
    return conn


def search_clause(q: str, text_cols: list[str], amount_cols: list[str] = (), extra: list[str] = ()) -> tuple[str, list]:
    """Forgiving search used everywhere: case, spaces, dashes and underscores are ignored ('PAY-9013' finds 'PAY9013'),
    and a number also matches amounts. Returns (sql condition, args)."""
    import re as _re
    key = _re.sub(r"[^A-Z0-9]", "", (q or "").upper())
    def norm(c):
        e = f"UPPER(COALESCE({c}, ''))"
        for ch in ("-", " ", "_", "#", ":", "/", "."):
            e = f"REPLACE({e}, '{ch}', '')"
        return e
    parts, args = [], []
    if key:
        for c in text_cols:
            parts.append(f"({norm(c)} LIKE ? OR UPPER(COALESCE({c}, '')) LIKE ?)")
            args += [f"%{key}%", f"%{q.strip().upper()}%"]
        for e in extra:  # sub-queries with a single ? for the normalised key
            parts.append(e.replace("{norm}", norm("x.uid")))
            args.append(f"%{key}%")
    try:
        v = float(str(q).replace("$", "").replace(",", "").strip())
        for c in amount_cols:
            parts.append(f"ABS(COALESCE({c}, 0) - ?) < 0.005")
            args.append(v)
    except ValueError:
        pass
    return ("(" + " OR ".join(parts) + ")") if parts else "1=1", args


def rows(conn, sql: str, args: tuple = ()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def one(conn, sql: str, args: tuple = ()) -> dict | None:
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------------ audit (hash-chained)

def _hash(prev: str, at: str, actor: str, event: str, entity: str, detail: str) -> str:
    return hashlib.sha256("|".join([prev, at, actor, event, entity, detail]).encode()).hexdigest()


def audit(conn, actor: str, event: str, entity: str, detail: dict) -> str:
    last = conn.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
    prev = last["hash"] if last else "GENESIS"
    at = now()
    d = json.dumps(detail, sort_keys=True, default=str)
    conn.execute(
        "INSERT INTO audit(at, actor, event, entity, detail_json, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
        (at, actor, event, entity, d, prev, h := _hash(prev, at, actor, event, entity, d)),
    )
    return h


def verify_audit(conn) -> dict:
    prev = "GENESIS"
    n = 0
    for r in conn.execute("SELECT * FROM audit ORDER BY id"):
        n += 1
        expect = _hash(prev, r["at"], r["actor"], r["event"], r["entity"], r["detail_json"])
        if r["prev_hash"] != prev or r["hash"] != expect:
            return {"ok": False, "entries": n, "broken_at": r["id"]}
        prev = r["hash"]
    return {"ok": True, "entries": n, "head": prev}


# ------------------------------------------------------------------ settings

def get_setting(conn, key: str, default=None):
    r = conn.execute("SELECT value_json FROM setting WHERE key=?", (key,)).fetchone()
    return json.loads(r["value_json"]) if r else default


def set_setting(conn, key: str, value) -> None:
    conn.execute("INSERT INTO setting(key, value_json) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                 (key, json.dumps(value)))
