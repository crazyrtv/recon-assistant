"""The same application code on PostgreSQL (embedded server via `pgserver`; skipped if not installed)."""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
pgserver = pytest.importorskip("pgserver")
pytest.importorskip("psycopg")


@pytest.fixture(scope="module")
def pg_url():
    srv = pgserver.get_server(tempfile.mkdtemp(prefix="pg-"), cleanup_mode="stop")
    old = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = srv.get_uri()
    os.environ["RECON_SCHEDULER"] = "0"
    yield srv.get_uri()
    if old is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = old


def test_everything_runs_on_postgres(pg_url, tmp_path):
    from app import db, importer, report, scheduler, service, synth
    from app.engine import reconcile
    from app.engine.evaluate import cases_from_run, evaluate
    from app.storage import backend

    assert backend().dialect == "postgres"
    conn = db.connect("pg-sample", create=True)
    assert "pg-sample" in db.list_workspaces() and db.exists("pg-sample")
    importer.import_file(conn, ROOT / "data" / "sample" / "A1 Sample Data.xlsx")
    again = importer.import_file(conn, ROOT / "data" / "sample" / "A1 Sample Data.xlsx")
    assert sum(s["rows_new"] for s in again["sheets"] if s["type"] != "answer_key") == 0
    r = service.run(conn, "test")
    ev = evaluate(conn, cases_from_run(conn, r["run_id"]))
    assert ev["full_accuracy"] == 1.0 and r["stats"]["bridge"]["unexplained"] == 0

    # decisions, concurrency guard, learning loop, rules, assignment, presence, digest, report, audit chain
    case = db.one(conn, "SELECT * FROM recon_case WHERE run_id=? AND route='exception' LIMIT 1", (r["run_id"],))
    service.review(conn, case["id"], {"action": "accept", "reviewer": "Alex Rivera", "reason": "ok", "seen_reviewed_at": None})
    with pytest.raises(service.ConflictError):
        service.review(conn, case["id"], {"action": "reject", "reviewer": "Jordan Lee", "reason": "no", "seen_reviewed_at": None})
    pid = service.create_manual_proposal(conn, {"routing": {"signoff_threshold": 750.0}}, "Raise sign-off value", "test", "Alex Rivera")
    bt = service.backtest(conn, pid)
    assert "changed" in bt
    out = service.decide(conn, pid, "approve", "Sam Patel", "fine")
    assert out["version"] == 2
    ids = [x["id"] for x in db.rows(conn, "SELECT id FROM recon_case WHERE run_id=? AND route='exception'", (out["run"]["run_id"],))]
    assert service.assign(conn, ids[:3], "Priya Shah", "Sam Patel")["assigned"] == 3
    service.presence(conn, "Alex Rivera", case["case_key"])
    assert service.presence(conn, "Jordan Lee", case["case_key"])[0]["user"] == "Alex Rivera"
    assert service.digest_of(conn)["counts"] is not None
    assert "Every bank dollar explained" in report.build(conn)
    assert db.verify_audit(conn)["ok"]
    from app import closing, risk
    ck = closing.checklist(conn)
    assert ck["period"] == "2026-09"
    closing.approve_all_bulk(conn, "Alex Rivera")
    closed = closing.close_period(conn, "Sam Patel", "Sept", force_reason="test")
    assert len(closed["pack_sha256"]) == 64 and closing.closed(conn, "2026-09-15")
    assert closing.approvals_register(conn) and closing.receipting(conn) and closing.audit_sample(conn, 5)
    assert risk.overview(conn)["summary"] is not None
    conn.close()

    # a synthetic month and a scheduled run with the inbox
    conn = db.connect("pg-daily", create=True)
    scheduler.ensure_default(conn)
    conn.close()
    data = synth.generate(800, seed=12)
    for cut, sl in synth.daily_slices(data, cutoff_days=(15, 30)):
        synth.write_slice(sl, scheduler.inbox_dir("pg-daily"), f"exports_{cut}.xlsx")
        res = scheduler.execute("pg-daily", "test", "schedule:Daily reconciliation", True)
    conn = db.connect("pg-daily")
    v, params = reconcile.active_ruleset(conn)
    ev = evaluate(conn, reconcile.run_engine(conn, params)["cases"])
    assert ev["exception_recall"] == 1.0 and ev["full_accuracy"] >= 0.99
    assert res["digest"]["resolved"] > 0
    conn.close()
