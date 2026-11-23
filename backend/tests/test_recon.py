import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["RECON_WORKSPACES"] = tempfile.mkdtemp(prefix="recon-test-")
os.environ["RECON_INBOX"] = tempfile.mkdtemp(prefix="recon-inbox-")
os.environ["RECON_SCHEDULER"] = "0"
os.environ["RECON_LOG_FILE"] = ""
os.environ["RECON_ARCHIVE"] = tempfile.mkdtemp(prefix="recon-archive-")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, importer, synth  # noqa: E402
from app.engine import reconcile  # noqa: E402
from app.engine.evaluate import evaluate  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE = ROOT / "data" / "sample" / "A1 Sample Data.xlsx"
client = TestClient(app)


def fresh(name: str):
    p = db.ws_path(name)
    for suffix in ("", "-wal", "-shm"):
        Path(str(p) + suffix).unlink(missing_ok=True)
    return db.connect(name, create=True)


# ------------------------------------------------------------------ engine

def test_sample_matches_answer_key_exactly():
    conn = fresh("s1")
    importer.import_file(conn, SAMPLE)
    v, params = reconcile.active_ruleset(conn)
    res = reconcile.run_engine(conn, params)
    ev = evaluate(conn, res["cases"])
    assert ev["n"] == 27   # the A1 sample + donor history (2 gifts) + fraud patterns (5 gifts)
    assert ev["status_accuracy"] == 1.0, ev["mismatches"]
    assert ev["link_accuracy"] == 1.0, ev["mismatches"]
    assert res["stats"]["bridge"]["unexplained"] == 0


def test_reimport_is_idempotent_and_keeps_in_file_duplicates():
    conn = fresh("s2")
    first = importer.import_file(conn, SAMPLE)
    again = importer.import_file(conn, SAMPLE)
    stripe1 = next(s for s in first["sheets"] if s["sheet"] == "Stripe")
    stripe2 = next(s for s in again["sheets"] if s["sheet"] == "Stripe")
    assert stripe1["rows_new"] == 34          # 5 in-file repeats are kept (and flagged later)
    assert stripe2["rows_new"] == 0 and stripe2["rows_already_seen"] == 34


def test_every_source_row_is_preserved_with_location():
    conn = fresh("s3")
    importer.import_file(conn, SAMPLE)
    r = db.one(conn, "SELECT * FROM source_row WHERE uid='proc:S5009#2'")
    assert r["sheet"] == "Stripe" and r["row_number"] == 8
    assert json.loads(r["raw_json"])["StripeID"] == "S5009"


@pytest.mark.parametrize("seed", [3, 11])
def test_synthetic_accuracy_and_recall(seed, tmp_path):
    conn = fresh(f"syn{seed}")
    synth.generate(1500, seed=seed, out_dir=tmp_path)
    importer.import_file(conn, tmp_path / "synthetic_202609_1500.xlsx")
    v, params = reconcile.active_ruleset(conn)
    res = reconcile.run_engine(conn, params)
    ev = evaluate(conn, res["cases"])
    assert ev["exception_recall"] == 1.0, ev["mismatches"][:5]   # no exception may be hidden as a match
    assert ev["full_accuracy"] >= 0.99, ev["mismatches"][:5]
    assert res["stats"]["bridge"]["unexplained"] == 0


def test_csv_exports_import_like_the_workbook(tmp_path):
    synth.generate(400, seed=5, out_dir=tmp_path)
    conn = fresh("csv")
    for f in sorted((tmp_path / "synthetic_202609_400_csv").glob("*.csv")):
        importer.import_file(conn, f)
    assert conn.execute("SELECT COUNT(*) FROM donation").fetchone()[0] > 300
    assert conn.execute("SELECT COUNT(*) FROM fx_rate").fetchone()[0] > 30
    assert conn.execute("SELECT COUNT(*) FROM answer_key").fetchone()[0] > 300


# ------------------------------------------------------------------ API + human in the loop + learning

def H(ws):
    return {"X-Workspace": ws}


def test_review_flow_learning_loop_and_audit(tmp_path):
    r = client.post("/api/workspaces", json={"name": "loop", "seed": "synthetic", "size": 600, "random_seed": 9})
    assert r.status_code == 200, r.text
    h = H("loop")
    ov = client.get("/api/overview", headers=h).json()
    assert ov["stats"]["bridge"]["unexplained"] == 0

    # Unusual 5-day Stripe settlements -> reviewers approve with "teach" -> lag proposal.
    lst = client.get("/api/cases", headers=h, params={"flag": "unusual_lag", "limit": 50}).json()
    assert lst["total"] >= 3
    for it in lst["items"][:3]:
        rv = client.post(f"/api/cases/{it['id']}/review", headers=h,
                         json={"action": "accept", "reviewer": "Alex Rivera", "reason": "Stripe weekend payouts take 5 days", "teach": True})
        assert rv.status_code == 200, rv.text
    rules = client.get("/api/rules", headers=h).json()
    prop = next(p for p in rules["proposals"] if "settlement" in p["patch"])
    assert prop["patch"] == {"settlement": {"Stripe": {"max_lag_days": 5}}}

    # Reviewers cannot change rules; approvers must; backtest shows the effect.
    bad = client.post(f"/api/rules/proposals/{prop['id']}/decide", headers=h, json={"decision": "approve", "by": "Alex Rivera"})
    assert bad.status_code == 403
    bt = client.post(f"/api/rules/proposals/{prop['id']}/backtest", headers=h).json()
    assert bt["changed"] >= 1
    ok = client.post(f"/api/rules/proposals/{prop['id']}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "Agreed"})
    assert ok.status_code == 200 and ok.json()["version"] == 2
    after = client.get("/api/cases", headers=h, params={"flag": "unusual_lag"}).json()
    assert after["total"] == 0

    # Decisions survive re-runs when the evidence is unchanged.
    reviewed = client.get("/api/cases", headers=h, params={"state": "accepted"}).json()
    assert reviewed["total"] >= 3

    # Bulk approval only for low-value, high-confidence matches.
    bulk = client.get("/api/cases", headers=h, params={"route": "bulk", "state": "pending", "limit": 20}).json()["items"]
    exc = client.get("/api/cases", headers=h, params={"route": "exception", "limit": 1}).json()["items"]
    res = client.post("/api/cases/bulk-accept", headers=h, json={"ids": [b["id"] for b in bulk] + [exc[0]["id"]], "reviewer": "Jordan Lee"}).json()
    assert res["accepted"] == len(bulk) and exc[0]["id"] in res["skipped"]

    # A reason is optional, but a correction must say what it corrects to.
    one = client.get("/api/cases", headers=h, params={"status": "FEE_ANOMALY", "limit": 1}).json()["items"][0]
    nr = client.post(f"/api/cases/{one['id']}/review", headers=h, json={"action": "correct", "reviewer": "Alex Rivera"})
    assert nr.status_code == 400

    # Tamper-evident audit trail.
    au = client.get("/api/audit", headers=h).json()
    assert au["verify"]["ok"] and au["verify"]["entries"] > 10
    conn = db.connect("loop")
    conn.execute("UPDATE audit SET detail_json='{}' WHERE id=3")
    conn.commit()
    assert db.verify_audit(conn)["ok"] is False


def test_ambiguous_link_correction_is_remembered(tmp_path):
    r = client.post("/api/workspaces", json={"name": "amb", "seed": "synthetic", "size": 600, "random_seed": 4})
    assert r.status_code == 200
    h = H("amb")
    lst = client.get("/api/cases", headers=h, params={"status": "AMBIGUOUS", "q": "ETR", "limit": 20}).json()["items"]
    gift_case = next(c for c in lst if c["case_key"].startswith("REF:ETR"))
    d = client.get(f"/api/cases/{gift_case['id']}", headers=h).json()
    assert d["candidates"], d
    cand = d["candidates"][0]
    rv = client.post(f"/api/cases/{gift_case['id']}/review", headers=h, json={
        "action": "correct", "final_status": "MATCHED", "reviewer": "Alex Rivera", "reason": "Name on e-transfer confirmed with donor",
        "link_changes": [{"uid": cand["uid"], "action": "link"}]}).json()
    assert rv["run"]["run_id"]
    new = client.get("/api/cases", headers=h, params={"q": gift_case["case_key"]}).json()["items"]
    nd = client.get(f"/api/cases/{new[0]['id']}", headers=h).json()
    assert any(l["uid"] == cand["uid"] and l["method"] == "reviewer" for l in nd["links"])


def test_summary_and_export():
    h = H("sample")
    s = client.get("/api/summary", headers=h).json()
    assert "Bridge" in s["markdown"] and "Unexplained difference | 0.00" in s["markdown"]
    x = client.get("/api/export.xlsx", headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    e = client.get("/api/economics", headers=h).json()
    assert e["rows"] and "payback_months" in e["rows"][0]


# ------------------------------------------------------------------ daily operation

def test_daily_exports_scheduler_and_history(tmp_path):
    from app import scheduler, service
    ws = "daily"
    conn = fresh(ws)
    reconcile.active_ruleset(conn)
    scheduler.ensure_default(conn)
    conn.close()
    data = synth.generate(1200, seed=8)
    runs = []
    for cut, sl in synth.daily_slices(data):
        synth.write_slice(sl, scheduler.inbox_dir(ws), f"exports_{cut}.xlsx")
        sid = db.one(db.connect(ws), "SELECT id FROM schedule LIMIT 1")["id"]
        res = scheduler.execute(ws, "scheduler (test)", "schedule:Daily reconciliation", True, sid)
        runs.append(res)
        assert not scheduler.inbox_files(ws)          # picked up and moved to processed/
    conn = db.connect(ws)
    # Day 1 must not call not-yet-due deposits "missing": the cut-off is the bank data date.
    r1 = db.one(conn, "SELECT * FROM run ORDER BY id LIMIT 1")
    assert r1["as_of"] <= "2026-09-10" and r1["trigger"].startswith("schedule:")
    # Corrected gift amounts in later exports replace the old rows (kept for audit, inactive).
    assert conn.execute("SELECT COUNT(*) FROM donation WHERE active=0 AND superseded_by IS NOT NULL").fetchone()[0] >= 1
    # Something unreconciled on an earlier day is reported as resolved later.
    assert sum(r["digest"]["resolved"] for r in runs[1:]) > 0
    resolved = service.digest_of(conn, runs[1]["run_id"])["resolved"]
    assert any(x["was"] == "AMOUNT_MISMATCH" for x in resolved)
    # History is kept per item across runs; first_seen is the first day it appeared.
    key = resolved[0]["case_key"]
    seen = {r["first_seen"] for r in db.rows(conn, "SELECT first_seen FROM recon_case WHERE case_key=?", (key,))}
    assert len(seen) == 1
    # Final day against the full answer key.
    v, params = reconcile.active_ruleset(conn)
    ev = evaluate(conn, reconcile.run_engine(conn, params)["cases"])
    assert ev["exception_recall"] == 1.0 and ev["full_accuracy"] >= 0.99, ev["mismatches"][:5]


def test_two_reviewers_same_item_and_assignment():
    r = client.post("/api/workspaces", json={"name": "team", "seed": "synthetic", "size": 600, "random_seed": 6})
    assert r.status_code == 200
    h = H("team")
    item = client.get("/api/cases", headers=h, params={"route": "exception", "limit": 1}).json()["items"][0]
    d = client.get(f"/api/cases/{item['id']}", headers=h).json()
    first = client.post(f"/api/cases/{item['id']}/review", headers=h, json={"action": "accept", "reviewer": "Alex Rivera",
                                                                           "reason": "checked", "seen_reviewed_at": d["reviewed_at"]})
    assert first.status_code == 200
    stale = client.post(f"/api/cases/{item['id']}/review", headers=h, json={"action": "reject", "reviewer": "Jordan Lee",
                                                                           "reason": "looks wrong", "seen_reviewed_at": d["reviewed_at"]})
    assert stale.status_code == 409 and "Alex Rivera" in stale.json()["detail"]
    # A decision made on an item from an older run lands on the same item in the latest run.
    other = client.get("/api/cases", headers=h, params={"route": "signoff", "limit": 1}).json()["items"][0]
    client.post("/api/runs", headers=h, json={"actor": "Sam Patel"})
    ok = client.post(f"/api/cases/{other['id']}/review", headers=h, json={"action": "accept", "reviewer": "Priya Shah", "reason": "fine"})
    assert ok.status_code == 200 and ok.json()["case_id"] != other["id"]
    # Work assignment: only managers assign others; associates can take unassigned items.
    no = client.post("/api/assign/auto", headers=h, json={"by": "Alex Rivera", "people": ["Alex Rivera", "Jordan Lee"]})
    assert no.status_code == 403
    yes = client.post("/api/assign/auto", headers=h, json={"by": "Sam Patel", "people": ["Alex Rivera", "Jordan Lee", "Priya Shah"]}).json()
    assert yes["assigned"] > 0 and all(v["items"] > 0 for v in yes["plan"].values())
    mine = client.get("/api/cases", headers=h, params={"assignee": "Jordan Lee", "state": "pending"}).json()
    assert mine["total"] > 0
    t = client.get("/api/team", headers=h).json()
    assert sum(p["assigned"] for p in t["people"]) >= yes["assigned"]
    pres = client.post("/api/presence", headers=h, json={"user": "Alex Rivera", "case_key": item["case_key"]})
    pres2 = client.post("/api/presence", headers=h, json={"user": "Jordan Lee", "case_key": item["case_key"]}).json()
    assert any(p["user"] == "Alex Rivera" for p in pres2)
    rep = client.get("/api/report.html", headers=h)
    assert rep.status_code == 200 and "Every bank dollar explained" in rep.text and "data:image/png;base64" in rep.text


def test_four_day_demo_files_tell_the_intended_story(tmp_path):
    import subprocess
    from app import service
    out = tmp_path / "days"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_daily_files.py"), str(out)], check=True, capture_output=True)
    conn = fresh("fourdays")
    reconcile.active_ruleset(conn)
    got = {}
    for i, day in enumerate(sorted(p for p in out.iterdir() if p.is_dir())):
        for f in sorted(day.glob("*.csv")):
            importer.import_file(conn, f, "test")
        r = service.run(conn, "test", "upload")
        got[i + 1] = {c["case_key"]: c for c in db.rows(conn, "SELECT * FROM recon_case WHERE run_id=?", (r["run_id"],))}
    S = lambda d, k: got[d][k]["status"]
    assert S(1, "REF:PAY7031") == "MISSING_DONATION" and S(2, "REF:PAY7031") == "MATCHED"          # gift entered late
    assert S(1, "REF:PAY7032") == "MISSING_PROCESSOR" and S(2, "REF:PAY7032") == "MATCHED"         # late Stripe export
    assert [S(d, "REF:PAY7033") for d in (1, 2, 3)] == ["IN_TRANSIT"] * 3 and S(4, "REF:PAY7033") == "MATCHED_TIMING"
    assert S(3, "REF:PAY7034") == "IN_TRANSIT" and S(4, "REF:PAY7034") == "MISSING_DEPOSIT"       # becomes overdue on day 4
    assert S(1, "REF:CHQ4472") == "GL_ISSUE" and S(2, "REF:CHQ4472") == "MATCHED"                 # corrected journal replaces old
    assert S(2, "REF:ETR502") == "AMBIGUOUS" and S(3, "REF:ETR502") == "MATCHED"                  # clears when Rosa's transfer lands
    assert S(3, "REF:PAY7041") == "REFUND" and S(4, "REF:PAY7041") == "REFUND"
    assert got[1]["REF:PAY7033"]["route"] == "exception" and got[1]["REF:PAY7033"]["band"] != "unsure"  # not-yet-due: a low-concern exception
    stats = json.loads(db.one(conn, "SELECT stats_json FROM run ORDER BY id DESC LIMIT 1")["stats_json"])
    assert stats["bridge"]["unexplained"] == 0
    refund = db.one(conn, "SELECT guidance_json FROM recon_case WHERE case_key='REF:PAY7041' ORDER BY id DESC LIMIT 1")
    assert "Re-issue the tax receipt" in refund["guidance_json"]


def test_full_refund_guidance_explains_the_kept_fee():
    from app.engine import playbook
    steps = playbook.build("REFUND", {"gross": 2500, "refunds": -2500, "fee": -75, "deposit": -75}, [{"code": "quick_large_refund"}],
                           [{"id": "gl_refund", "result": "pass", "actual": 2500, "expected": 2500}], "Fundraise Up")
    text = " ".join(s["text"] for s in steps)
    assert "keeps its $75.00 fee" in text and "Void the tax receipt" in text and "fraud" in text


def test_local_llama_provider_falls_back_when_not_running():
    from app.engine import ai
    from app.engine.params import DEFAULT_PARAMS, deep_merge
    params = deep_merge(DEFAULT_PARAMS, {"ai": {"provider": "local", "local_url": "http://127.0.0.1:9", "local_timeout": 2}})
    adv = ai.advise(params, {"status": "UNIDENTIFIED_DEPOSIT", "explanation": "", "checks": [], "guidance": []},
                    [{"source": "bank", "description": "INTEREST PAID"}], [])
    assert adv["provider"] == "offline" and "not reachable" in adv["error"] and "interest" in adv["hypothesis"].lower()


def test_certain_band_for_exact_matches():
    conn = fresh("band")
    importer.import_file(conn, SAMPLE)
    v, params = reconcile.active_ruleset(conn)
    cases = {c["case_key"]: c for c in reconcile.run_engine(conn, params)["cases"]}
    assert cases["REF:PAY9001"]["band"] == "certain"
    assert cases["REF:PAY9021"]["band"] != "certain"


def test_ai_providers_are_pluggable():
    """Local Llama (Ollama API) and any OpenAI-compatible server, against tiny fake servers."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from app.engine import ai
    from app.engine.params import DEFAULT_PARAMS, deep_merge
    answer = {"hypothesis": "It is Robert", "suggested_status": "MATCHED", "suggested_candidate": "bank:B1#1", "confidence": 0.9,
              "reasoning": ["BOB is short for Robert"], "checks_for_reviewer": ["Confirm payer"]}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["messages"][0]["role"] == "system"
            out = ({"model": body["model"], "message": {"content": json.dumps(answer)}} if self.path == "/api/chat"
                   else {"model": body["model"], "choices": [{"message": {"content": json.dumps(answer)}}]})
            data = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    case = {"status": "AMBIGUOUS", "explanation": "", "checks": [], "guidance": []}
    cands = [{"uid": "bank:B1#1", "label": "Deposit B1", "record": {"source": "bank", "description": "BOB OKAFOR"}}]
    for cfg in ({"provider": "local", "local_url": url, "local_model": "llama3.1:8b"},
                {"provider": "openai_compatible", "oc_url": url + "/v1", "oc_model": "my-model"}):
        params = deep_merge(DEFAULT_PARAMS, {"ai": cfg})
        adv = ai.advise(params, case, [], cands)
        assert adv["provider"] == cfg["provider"] and adv["suggested_uid"] == "bank:B1#1"
        assert adv["confidence"] == params["ai"]["max_confidence"]   # capped: AI never looks certain
    srv.shutdown()
    assert set(ai.PROVIDERS) >= {"local", "openai_compatible", "anthropic", "bedrock"}


def test_month_end_close_lock_packs_and_registers():
    import io, zipfile
    r = client.post("/api/workspaces", json={"name": "close", "seed": "sample"})
    assert r.status_code == 200
    h = H("close")
    ck = client.get("/api/close", headers=h).json()
    assert ck["period"] == "2026-09" and not ck["ready"]
    assert client.post("/api/close/approve-bulk", headers=h, json={"by": "Alex Rivera"}).json()["accepted"] == 10
    no = client.post("/api/close", headers=h, json={"by": "Alex Rivera", "note": "x"})
    assert no.status_code == 403                                   # reviewers cannot close
    no = client.post("/api/close", headers=h, json={"by": "Sam Patel", "note": "x"})
    assert no.status_code == 400 and "Not ready" in no.json()["detail"]
    ok = client.post("/api/close", headers=h, json={"by": "Sam Patel", "note": "September", "force_reason": "exceptions carried to October"}).json()
    assert len(ok["pack_sha256"]) == 64
    item = client.get("/api/cases", headers=h, params={"route": "exception", "limit": 1}).json()["items"][0]
    locked = client.post(f"/api/cases/{item['id']}/review", headers=h, json={"action": "accept", "reviewer": "Alex Rivera", "reason": "x"})
    assert locked.status_code == 409 and "closed by Sam Patel" in locked.json()["detail"]
    pack = zipfile.ZipFile(io.BytesIO(client.get("/api/close/pack.zip", headers=h).content))
    names = set(pack.namelist())
    assert {"1_visual_report.html", "3_approvals_register.csv", "4_receipting_actions.csv", "6_audit_trail.csv", "manifest.json"} <= names
    reg = client.get("/api/approvals", headers=h).json()
    assert len(reg) == 10 and all(x["audit_hash"] and x["by"] == "Alex Rivera" and x["basis"] == "bulk" for x in reg)
    rec = {x["item"]: x["action"] for x in client.get("/api/receipting", headers=h).json()}
    assert rec["REF:PAY9033"].startswith("Void") and rec["REF:PAY9021"].startswith("Re-issue for $45.00") and rec["REF:PAY9014"].startswith("Hold")
    year = zipfile.ZipFile(io.BytesIO(client.get("/api/audit/year-pack.zip", headers=h, params={"year": "2026"}).content))
    assert any(n.startswith("monthly_close_packs/close_2026-09") for n in year.namelist())
    assert len(client.get("/api/audit/sample", headers=h, params={"n": 10}).json()) == 10
    assert client.post("/api/close/reopen", headers=h, json={"by": "Sam Patel", "period": "2026-09", "note": "late bank correction"}).json()["status"] == "open"
    assert client.post(f"/api/cases/{item['id']}/review", headers=h, json={"action": "accept", "reviewer": "Alex Rivera", "reason": "ok"}).status_code == 200


def test_risk_view_finds_the_fraud_patterns():
    h = H("loop") if db.exists("loop") else None
    r = client.post("/api/workspaces", json={"name": "riskws", "seed": "synthetic", "size": 1500, "random_seed": 5})
    assert r.status_code == 200
    rv = client.get("/api/risk", headers=H("riskws")).json()
    codes = {s["code"] for s in rv["signals"]}
    assert {"card_testing", "possible_double_charge", "quick_large_refund", "over_refund"} <= codes
    assert rv["items"][0]["score"] >= 3 and rv["points"] and rv["daily"]


def test_rule_learning_demo_teach_once_then_approve(tmp_path):
    """The 5-gift learning dataset: one 'teach' -> proposal -> back-test -> manager approves -> the twin item is fixed."""
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_rule_learning_files.py"), str(tmp_path)], check=True, capture_output=True)
    assert client.post("/api/workspaces", json={"name": "teach1", "seed": "empty"}).status_code == 200
    h = H("teach1")
    files = [("files", (f.name, f.read_bytes(), "text/csv")) for f in sorted(tmp_path.glob("*.csv"))]
    assert client.post("/api/imports", headers=h, params={"actor": "Alex Rivera", "run": 1}, files=files).status_code == 200
    cases = lambda: {c["case_key"]: c for c in client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 50}).json()["items"]}
    c = cases()
    assert c["REF:PAY202"]["status"] == c["REF:PAY203"]["status"] == "FEE_ANOMALY"
    assert c["REF:PAY204"]["status"] == "MATCHED_TIMING" and c["REF:PAY205"]["route"] != "bulk"
    # 1. teach ONCE on the fee
    r = client.post(f"/api/cases/{c['REF:PAY202']['id']}/review", headers=h, json={"action": "correct", "final_status": "MATCHED", "reviewer": "Alex Rivera",
                                                                                    "reason": "International card - Stripe charges 3.5%", "teach": True}).json()
    assert len(r["proposals"]) == 1
    p = next(x for x in client.get("/api/rules", headers=h).json()["proposals"] if x["status"] == "open")
    assert "3.50%" in p["title"]
    bt = client.post(f"/api/rules/proposals/{p['id']}/backtest", headers=h).json()
    assert any(x["case_key"] == "REF:PAY203" and x["after"] == "MATCHED" for x in bt["changes"])
    assert client.post(f"/api/rules/proposals/{p['id']}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "Matches Stripe pricing"}).status_code == 200
    assert cases()["REF:PAY203"]["status"] == "MATCHED"
    # 2. teach ONCE on the 5-day settlement
    c = cases()
    r = client.post(f"/api/cases/{c['REF:PAY204']['id']}/review", headers=h, json={"action": "accept", "reviewer": "Alex Rivera",
                                                                                    "reason": "Weekend payouts take 5 days", "teach": True}).json()
    assert len(r["proposals"]) == 1
    p = next(x for x in client.get("/api/rules", headers=h).json()["proposals"] if x["status"] == "open")
    assert client.post(f"/api/rules/proposals/{p['id']}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "ok"}).json()["version"] == 3
    assert cases()["REF:PAY205"]["route"] == "bulk"


def test_ai_settings_cannot_point_at_other_server_secrets():
    """The OpenAI-compatible key setting names an env var; only AI key variables are allowed, so no other secret can leak."""
    body = {"provider": "openai_compatible", "by": "Sam Patel", "oc_url": "https://example.invalid/v1", "oc_key_env": "AWS_SECRET_ACCESS_KEY"}
    assert client.post("/api/settings/ai", headers=H("sample"), json=body).status_code == 400
    from app.engine.ai.providers import AIError, key_env_name
    with pytest.raises(AIError):
        key_env_name("DATABASE_URL")
    assert key_env_name(None) == "AI_API_KEY"


@pytest.mark.parametrize("fix", ["same_journal_corrected", "adjusting_entry"])
def test_ledger_fix_flows_back_and_clears_the_item(tmp_path, fix):
    """PAY111: ledger posted $25 for a $250 gift. Fixing it in the ledger and uploading the next export clears the item."""
    import io
    ws = f"glfix_{fix[:4]}"
    assert client.post("/api/workspaces", json={"name": ws, "seed": "empty"}).status_code == 200
    h = H(ws)
    learn = ROOT / "data" / "learn"
    files = [("files", (f.name, f.read_bytes(), "text/csv")) for f in sorted(learn.glob("*.csv"))]
    assert client.post("/api/imports", headers=h, params={"actor": "Alex Rivera", "run": 1}, files=files).status_code == 200
    case = lambda: next(c for c in client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 100}).json()["items"] if c["case_key"] == "REF:PAY111")
    c = case()
    assert c["status"] == "GL_ISSUE"
    detail = client.get(f"/api/cases/{c['id']}", headers=h).json()
    assert "instead of $250.00" in detail["explanation"] and "missing zero" in detail["explanation"]
    assert any("$225.00" in g["text"] for g in detail["guidance"])
    row = "J111R,2026-10-11,Donation Revenue,250.0,CAD,PAY111\n" if fix == "same_journal_corrected" else "J111R-ADJ,2026-10-12,Donation Revenue,225.0,CAD,PAY111\n"
    gl = "JournalID,Date,Account,Amount,Currency,PaymentRef\n" + row
    assert client.post("/api/imports", headers=h, params={"actor": "Alex Rivera", "run": 1}, files=[("files", ("gl_next_day.csv", gl.encode(), "text/csv"))]).status_code == 200
    assert case()["status"] == "MATCHED"


def test_claude_session_provider_and_auto_choice(tmp_path, monkeypatch):
    """'Automatic' prefers an API key, then the local Claude session, then offline; the session call is sandboxed."""
    from app.engine.ai import providers as prov
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\necho \"$@\" > \"$(dirname \"$0\")/args.txt\"; pwd > \"$(dirname \"$0\")/cwd.txt\"\n"
                    "echo '{\"is_error\":false,\"duration_ms\":900,\"total_cost_usd\":0.02,\"modelUsage\":{\"claude-sonnet-5-5\":{}},"
                    "\"structured_output\":{\"hypothesis\":\"Missing zero in J111R.\",\"suggested_status\":\"GL_ISSUE\",\"suggested_candidate\":\"\","
                    "\"confidence\":0.9,\"reasoning\":[\"$25 vs $250\"],\"checks_for_reviewer\":[\"Post +$225\"]}}'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert prov.resolve("auto") == "offline"            # tests switch the session off
    monkeypatch.setenv("RECON_AI_SESSION", "1")
    assert prov.resolve("auto") == "claude_session"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    assert prov.resolve("auto") == "anthropic"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    from app.engine.ai import core
    adv = core.advise({"ai": {"provider": "auto", "max_confidence": 0.6}}, {"status": "GL_ISSUE", "explanation": "x", "checks": [], "guidance": []}, [], [])
    assert adv["provider"] == "claude_session" and adv["model"] == "claude-sonnet-5-5" and adv["confidence"] == 0.6
    args = (tmp_path / "args.txt").read_text()
    assert "--tools  --strict-mcp-config" in args and "--no-session-persistence" in args   # no tools, no MCP servers, nothing saved
    assert "recon-ai-" in (tmp_path / "cwd.txt").read_text()                             # runs in an empty temp folder


def test_fx_learns_a_reference_rate_from_one_teach_and_still_flags_bad_conversions():
    """160 foreign-currency gifts, no rate file, ledger in the gift currency: everything starts as FX.
    One taught approval per currency -> proposal -> approval -> normal conversions match; inverted / off-rate ones stay flagged."""
    import io
    from openpyxl import Workbook
    import random
    rnd = random.Random(3)
    wb = Workbook(); g = wb.active; g.title = "Donations"
    s, b, l = wb.create_sheet("Stripe"), wb.create_sheet("Bank"), wb.create_sheet("GL")
    g.append(["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"])
    s.append(["TxnID", "Processor", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type", "PayoutID"])
    b.append(["DepositID", "Date", "Amount", "Currency", "PaymentRef", "Description"])
    l.append(["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef"])
    rate = {"USD": 1.365, "EUR": 1.47}
    for i in range(30):
        ccy = "USD" if i < 20 else "EUR"
        amt = round(rnd.uniform(20, 900), 2); fee = round(amt * 0.03, 2); net = round(amt - fee, 2)
        r = rate[ccy] * (1 + rnd.uniform(-0.01, 0.01))
        if i == 19:
            r = 1 / rate[ccy]          # applied the wrong way round
        d = f"2027-01-{(i % 20) + 1:02d}"
        g.append([f"G{i}", d, f"Donor {i}", amt, ccy, "Fundraise Up", f"PAYX{i}"])
        s.append([f"S{i}", "Stripe", d, amt, fee, net, ccy, f"PAYX{i}", "Charge", ""])
        b.append([f"B{i}", d, round(net * r, 2), "CAD", f"PAYX{i}", "STRIPE"])
        l.append([f"J{i}R", d, "Donation Revenue", amt, ccy, f"PAYX{i}"]); l.append([f"J{i}F", d, "Processing Fees", fee, ccy, f"PAYX{i}"])
    bio = io.BytesIO(); wb.save(bio)
    assert client.post("/api/workspaces", json={"name": "fxlearn", "seed": "empty"}).status_code == 200
    h = H("fxlearn")
    assert client.post("/api/imports", headers=h, params={"actor": "Alex Rivera", "run": 1}, files=[("files", ("Sources.xlsx", bio.getvalue(), "application/octet-stream"))]).status_code == 200
    cases = lambda: client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 100}).json()["items"]
    cs = cases()
    assert all(c["status"] == "FX" for c in cs)
    for ccy, key in (("USD", "REF:PAYX0"), ("EUR", "REF:PAYX20")):
        c = next(x for x in cs if x["case_key"] == key)
        client.post(f"/api/cases/{c['id']}/review", headers=h, json={"action": "accept", "reviewer": "Alex Rivera", "reason": "Rate checked", "teach": True})
    opened = [p for p in client.get("/api/rules", headers=h).json()["proposals"] if p["status"] == "open"]
    assert len(opened) == 2 and all("rate when no documented rate" in p["title"] for p in opened)
    for p in opened:
        assert client.post(f"/api/rules/proposals/{p['id']}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "ok"}).status_code == 200
    after = {c["case_key"]: c for c in cases()}
    assert after["REF:PAYX19"]["status"] == "FX" and any(f["code"] == "fx_rate_outlier" for f in after["REF:PAYX19"]["flags"])
    assert sum(c["status"] in ("MATCHED", "MATCHED_TIMING") for c in after.values()) == 29


def test_single_user_mode_can_approve_own_rule_change(monkeypatch):
    """One person: they teach, back-test and approve; the audit trail still shows who did each step."""
    from app import service
    assert client.post("/api/workspaces", json={"name": "solo1", "seed": "sample"}).status_code == 200
    h = H("solo1")
    body = {"patch": {"amount_tolerance": 0.02}, "title": "Rounding 2 cents", "description": "test", "by": "Sam Patel"}
    pid = client.post("/api/rules/proposals", headers=h, json=body).json()["id"]
    assert client.post(f"/api/rules/proposals/{pid}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "x"}).status_code == 403
    monkeypatch.setattr(service, "TEAM_MODE", False)
    assert client.post(f"/api/rules/proposals/{pid}/decide", headers=h, json={"decision": "approve", "by": "Sam Patel", "note": "x"}).status_code == 200


def test_payout_evidence_fx_exact_cents_and_invalid_values():
    """v3-style sources: Payouts / PayoutItems / FXRates sheets. Approved conversion matches; inverted rate, unapproved rate,
    a one-cent deposit difference, a charge listed twice and an impossible date never match automatically."""
    import io
    from openpyxl import Workbook
    wb = Workbook(); D = wb.active; D.title = "Donations"
    S, B, G, P, PI, FX = (wb.create_sheet(n) for n in ("Stripe", "Bank", "GL", "Payouts", "PayoutItems", "FXRates"))
    D.append(["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"])
    S.append(["StripeID", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type"])
    B.append(["DepositID", "Date", "Amount", "Currency", "PaymentRef", "PayoutID"])
    G.append(["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef", "PayoutID"])
    P.append(["PayoutID", "Date", "Amount", "Currency", "SourceCurrency", "SourceNet", "FXRateID", "AppliedRate", "ConversionFee", "RateDate"])
    PI.append(["ItemID", "PayoutID", "StripeID", "Net", "Currency"])
    FX.append(["FXRateID", "FromCurrency", "ToCurrency", "Rate", "RateDate", "ValidFrom", "ValidTo", "Approved", "EvidenceRef"])

    def case(n, ccy="CAD", gross=100.0, settle="CAD", fxid="", rate=None, applied=None, conv_fee=0.0, bank_delta=0.0, dup_item=False, sdate="2026-05-01"):
        fee = round(gross * 0.03, 2); net = round(gross - fee, 2)
        ref, po = f"PAY-{n}", f"PO-{n}"
        D.append([f"D{n}", "2026-05-01", f"Donor {n}", gross, ccy, "Fundraise Up", ref])
        S.append([f"S{n}", sdate, gross, fee, net, ccy, ref, "Charge"])
        from decimal import Decimal, ROUND_HALF_UP
        amt = float((Decimal(str(net)) * Decimal(str(applied or rate or 1)) - Decimal(str(conv_fee))).quantize(Decimal("0.01"), ROUND_HALF_UP)) if settle != ccy else net
        P.append([po, "2026-05-02", amt, settle, ccy, net, fxid, applied, conv_fee, "2026-05-02" if fxid else None])
        PI.append([f"I{n}", po, f"S{n}", net, ccy])
        if dup_item:
            PI.append([f"I{n}b", po, f"S{n}", net, ccy])
        B.append([f"B{n}", "2026-05-03", round(amt + bank_delta, 2), settle, ref, po])
        G.append([f"J{n}R", "2026-05-01", "Donation Revenue", gross, ccy, ref, po]); G.append([f"J{n}F", "2026-05-01", "Processing Fees", fee, ccy, ref, po])
    FX.append(["FX-OK", "USD", "CAD", 1.365, "2026-05-02", "2026-05-02", "2026-05-02", "true", "notice-1"])
    FX.append(["FX-NO", "USD", "CAD", 1.365, "2026-05-02", "2026-05-02", "2026-05-02", "false", "notice-2"])
    case(1)                                                                   # plain CAD match
    case(2, ccy="USD", fxid="FX-OK", rate=1.365, applied=1.365, conv_fee=1.50)  # approved conversion, fee deducted
    case(3, ccy="USD", fxid="FX-OK", rate=1.365, applied=round(1 / 1.365, 6))  # applied the wrong way round
    case(4, ccy="USD", fxid="FX-NO", rate=1.365, applied=1.365)              # rate not approved
    case(5, bank_delta=0.01)                                                  # deposit one cent off
    case(6, dup_item=True)                                                    # charge listed twice in the payout
    case(7, sdate="2026-02-30")                                               # impossible date
    bio = io.BytesIO(); wb.save(bio)
    assert client.post("/api/workspaces", json={"name": "v3fix", "seed": "empty"}).status_code == 200
    h = H("v3fix")
    assert client.post("/api/imports", headers=h, params={"actor": "Alex Rivera", "run": 1}, files=[("files", ("Sources.xlsx", bio.getvalue(), "application/octet-stream"))]).status_code == 200
    got = {c["case_key"]: c["status"] for c in client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 100}).json()["items"]}
    assert got["REF:PAY1"] in ("MATCHED", "MATCHED_TIMING") and got["REF:PAY2"] in ("MATCHED", "MATCHED_TIMING")
    assert got["REF:PAY3"] == "FX" and got["REF:PAY4"] == "FX"
    assert got["REF:PAY5"] == "DEPOSIT_VARIANCE"
    assert got["REF:PAY6"] == "PAYOUT_VARIANCE"
    assert got["REF:PAY7"] == "INVALID_DATA"


def test_two_different_files_with_the_same_name_are_both_kept():
    """'Sources.xlsx' from two systems: the inbox keeps both (second becomes 'Sources (2).csv'); an identical copy is skipped;
    both are imported and nothing is counted twice."""
    assert client.post("/api/workspaces", json={"name": "samename", "seed": "empty"}).status_code == 200
    h = H("samename")
    a = b"GiftID,Date,Donor,Amount,Currency,Channel,PaymentRef\nG1,2026-05-01,A,10,CAD,Fundraise Up,PAY1\n"
    b = b"GiftID,Date,Donor,Amount,Currency,Channel,PaymentRef\nG2,2026-05-02,B,20,CAD,Fundraise Up,PAY2\n"
    r = client.post("/api/inbox", headers=h, files=[("files", ("Sources.csv", a, "text/csv")), ("files", ("Sources.csv", b, "text/csv")),
                                                  ("files", ("Sources.csv", a, "text/csv"))]).json()
    names = [x["name"] for x in r["saved"]]
    assert names[:2] == ["Sources.csv", "Sources (2).csv"] and r["saved"][2].get("skipped")
    assert sorted(f["name"] for f in r["inbox"]) == ["Sources (2).csv", "Sources.csv"]
    assert client.post("/api/runs", headers=h, json={"actor": "Alex Rivera", "import_inbox": True}).status_code == 200
    gifts = client.get("/api/records", headers=h, params={"source": "gift"}).json()
    assert gifts["total"] == 2


def test_single_user_teach_applies_rule_straight_away_and_next_run_uses_it(monkeypatch):
    """One person, foreign-currency gifts with no rate file: confirm one with Teach -> the rate rule is applied at once,
    the other gifts at that rate match, a later run keeps using it, and the change can be undone."""
    import io
    from openpyxl import Workbook
    from app import service
    monkeypatch.setattr(service, "TEAM_MODE", False)
    wb = Workbook(); g = wb.active; g.title = "Donations"
    s, b, l = wb.create_sheet("Stripe"), wb.create_sheet("Bank"), wb.create_sheet("GL")
    g.append(["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"])
    s.append(["TxnID", "Processor", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type", "PayoutID"])
    b.append(["DepositID", "Date", "Amount", "Currency", "PaymentRef", "Description"])
    l.append(["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef"])
    for i in range(5):
        amt = 100.0 + i; fee = round(amt * 0.03, 2); net = round(amt - fee, 2); d = f"2027-01-0{i + 1}"
        g.append([f"G{i}", d, f"Donor {i}", amt, "USD", "Fundraise Up", f"PAYU{i}"])
        s.append([f"S{i}", "Stripe", d, amt, fee, net, "USD", f"PAYU{i}", "Charge", ""])
        b.append([f"B{i}", d, round(net * 1.365, 2), "CAD", f"PAYU{i}", "STRIPE"])
        l.append([f"J{i}R", d, "Donation Revenue", amt, "USD", f"PAYU{i}"]); l.append([f"J{i}F", d, "Processing Fees", fee, "USD", f"PAYU{i}"])
    bio = io.BytesIO(); wb.save(bio)
    assert client.post("/api/workspaces", json={"name": "solofx", "seed": "empty"}).status_code == 200
    h = H("solofx")
    client.post("/api/imports", headers=h, params={"actor": "Sam Patel", "run": 1}, files=[("files", ("Sources.xlsx", bio.getvalue(), "application/octet-stream"))])
    cases = lambda: {c["case_key"]: c for c in client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 50}).json()["items"]}
    assert all(c["status"] == "FX" for c in cases().values())
    r = client.post(f"/api/cases/{cases()['REF:PAYU0']['id']}/review", headers=h,
                    json={"action": "accept", "reviewer": "Sam Patel", "reason": "Rate checked against Bank of Canada", "teach": True}).json()
    assert r["applied"] and "USD to CAD" in r["applied"][0]
    assert all(c["status"].startswith("MATCHED") for k, c in cases().items() if k != "REF:PAYU0")
    assert client.post("/api/runs", headers=h, json={"actor": "Sam Patel"}).status_code == 200          # scheduled / Run now
    assert all(c["status"].startswith("MATCHED") for k, c in cases().items() if k != "REF:PAYU0")
    hist = client.get("/api/rules", headers=h).json()["versions"]
    assert client.post("/api/rules/rollback", headers=h, json={"version": hist[-1]["version"], "by": "Sam Patel", "note": "undo"}).status_code == 200
    assert cases()["REF:PAYU1"]["status"] == "FX"


def test_team_demo_workbook_every_case_lands_as_the_guide_says(tmp_path):
    """The demo workbook regenerates and self-checks all 33 cases plus the three teach-once demos."""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_team_demo.py"), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all land where expected" in r.stdout and r.stdout.count("teach:") == 4
    assert (tmp_path / "WaterAid_Team_Demo.xlsx").exists() and (tmp_path / "DEMO_GUIDE.md").exists()


def test_learned_fx_rate_is_per_currency_pair(monkeypatch):
    """A GBP gift banked in US dollars teaches GBP->USD only; GBP gifts banked in CAD still need their own rate."""
    import io
    from openpyxl import Workbook
    from app import service
    monkeypatch.setattr(service, "TEAM_MODE", False)
    wb = Workbook(); g = wb.active; g.title = "Donations"
    s, b, l = wb.create_sheet("Stripe"), wb.create_sheet("Bank"), wb.create_sheet("GL")
    g.append(["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"])
    s.append(["TxnID", "Processor", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type", "PayoutID"])
    b.append(["DepositID", "Date", "Amount", "Currency", "PaymentRef", "Description"])
    l.append(["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef"])
    for i, (to, rate) in enumerate((("USD", 1.25), ("USD", 1.25), ("CAD", 1.72), ("CAD", 1.72))):
        amt = 100.0 + i; fee = round(amt * 0.03, 2); net = round(amt - fee, 2); d = f"2027-01-0{i + 1}"
        g.append([f"G{i}", d, f"Donor {i}", amt, "GBP", "Fundraise Up", f"PAYG{i}"])
        s.append([f"S{i}", "Stripe", d, amt, fee, net, "GBP", f"PAYG{i}", "Charge", ""])
        b.append([f"B{i}", d, round(net * rate, 2), to, f"PAYG{i}", "STRIPE"])
        l.append([f"J{i}R", d, "Donation Revenue", amt, "GBP", f"PAYG{i}"]); l.append([f"J{i}F", d, "Processing Fees", fee, "GBP", f"PAYG{i}"])
    bio = io.BytesIO(); wb.save(bio)
    assert client.post("/api/workspaces", json={"name": "fxpair", "seed": "empty"}).status_code == 200
    h = H("fxpair")
    client.post("/api/imports", headers=h, params={"actor": "Sam Patel", "run": 1}, files=[("files", ("Sources.xlsx", bio.getvalue(), "application/octet-stream"))])
    cases = lambda: {c["case_key"]: c["status"] for c in client.get("/api/cases", headers=h, params={"assignee": "all", "state": "", "limit": 50}).json()["items"]}
    cid = next(c["id"] for c in client.get("/api/cases", headers=h, params={"q": "PAYG0", "state": ""}).json()["items"])
    r = client.post(f"/api/cases/{cid}/review", headers=h, json={"action": "accept", "reviewer": "Sam Patel", "reason": "ok", "teach": True}).json()
    assert "GBP to USD" in r["applied"][0]
    st = cases()
    assert st["REF:PAYG1"].startswith("MATCHED")                     # same pair -> fixed
    assert st["REF:PAYG2"] == "FX" and st["REF:PAYG3"] == "FX"         # GBP -> CAD is a different rate: not touched


def test_teach_that_learns_nothing_says_why():
    """Ticking Teach where no rule can be learned (here: a conversion whose FX evidence is unapproved) explains itself."""
    import subprocess, tempfile
    d = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_team_demo.py"), str(d)], check=True, capture_output=True)
    assert client.post("/api/workspaces", json={"name": "teachnote", "seed": "empty"}).status_code == 200
    h = H("teachnote")
    client.post("/api/imports", headers=h, params={"actor": "Sam Patel", "run": 1},
                files=[("files", ("WaterAid_Team_Demo.xlsx", (d / "WaterAid_Team_Demo.xlsx").read_bytes(), "application/octet-stream"))])
    cid = next(c["id"] for c in client.get("/api/cases", headers=h, params={"q": "PAY302", "state": ""}).json()["items"])
    r = client.post(f"/api/cases/{cid}/review", headers=h, json={"action": "accept", "reviewer": "Sam Patel", "reason": "looks good", "teach": True}).json()
    assert not r["proposals"] and "not approved" in r["teach_note"] and "FX rates sheet" in r["teach_note"]


def test_donors_recurring_trusted_and_download():
    """Donors page: monthly givers with clean gifts are Trusted; a refunded giver needs care; the list downloads as Excel / CSV."""
    import io, subprocess, tempfile
    from openpyxl import load_workbook
    d = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_team_demo.py"), str(d)], check=True, capture_output=True)
    assert client.post("/api/workspaces", json={"name": "donors1", "seed": "empty"}).status_code == 200
    h = H("donors1")
    client.post("/api/imports", headers=h, params={"actor": "Sam Patel", "run": 1},
                files=[("files", ("WaterAid_Team_Demo.xlsx", (d / "WaterAid_Team_Demo.xlsx").read_bytes(), "application/octet-stream"))])
    data = client.get("/api/donors", headers=h).json()
    by = {x["donor"]: x for x in data["donors"]}
    assert by["Amara Okonkwo"]["segment"] == "trusted" and by["Amara Okonkwo"]["months"] == 3
    assert by["Jules Lindqvist"]["segment"] == "needs_care" and "refunded" in by["Jules Lindqvist"]["reach_out"]
    assert by["Noah Fitzgerald"]["segment"] == "recurring"
    x = client.get("/api/donors", headers=h, params={"format": "xlsx", "segment": "trusted"})
    ws_ = load_workbook(io.BytesIO(x.content)).active
    assert ws_.cell(1, 1).value == "Donor" and ws_.max_row == 1 + data["counts"]["trusted"]
    c = client.get("/api/donors", headers=h, params={"format": "csv", "segment": "all"}).content.decode("utf-8-sig")
    assert c.splitlines()[0].startswith("Donor,Group,Gifts") and len(c.splitlines()) == 1 + data["total"]


def test_watched_folder_imports_new_files_once(tmp_path):
    """A watched folder (e.g. OneDrive synced to this computer): each run imports new files; the same file is never imported twice."""
    (tmp_path / "gifts.csv").write_text("GiftID,Date,Donor,Amount,Currency,Channel,PaymentRef\nG1,2026-05-01,A,10,CAD,Fundraise Up,PAY1\n")
    assert client.post("/api/workspaces", json={"name": "watch1", "seed": "empty"}).status_code == 200
    h = H("watch1")
    assert client.post("/api/watch", headers=h, json={"folder": str(tmp_path / "nope")}).status_code == 400
    w = client.post("/api/watch", headers=h, json={"folder": str(tmp_path)}).json()
    assert w["exists"] and [f["imported"] for f in w["files"]] == [False]
    assert len(client.post("/api/runs", headers=h, json={"actor": "Alex Rivera", "import_inbox": True}).json()["imported"]) == 1
    assert len(client.post("/api/runs", headers=h, json={"actor": "Alex Rivera", "import_inbox": True}).json()["imported"]) == 0
    assert client.get("/api/watch", headers=h).json()["files"][0]["imported"] is True


def test_teaching_a_repeated_row_clears_identical_repeats_but_not_second_gift_records(monkeypatch):
    """Potential Duplicate confirmed with Teach: identical repeated Stripe rows are then counted once without review.
    A second, different gift record for the same payment still goes to a person."""
    from app import service
    monkeypatch.setattr(service, "TEAM_MODE", False)
    G = "GiftID,Date,Donor,Amount,Currency,Channel,PaymentRef\n"
    S = "TxnID,Processor,Date,Gross,Fee,Net,Currency,PaymentRef,Type,PayoutID\n"
    B = "DepositID,Date,Amount,Currency,PaymentRef,Description\n"
    for i in range(3):
        G += f"G{i},2026-05-0{i + 1},Donor {i},100,CAD,Fundraise Up,PAYD{i}\n"
        S += f"S{i},Stripe,2026-05-0{i + 1},100,3,97,CAD,PAYD{i},Charge,\n" * (2 if i < 2 else 1)   # S0 and S1 exported twice
        B += f"B{i},2026-05-0{i + 2},97,CAD,PAYD{i},STRIPE\n"
    G += "G9,2026-05-03,Donor 2,100,CAD,Fundraise Up,PAYD2\n"                                   # second gift record for PAYD2
    L = "JournalID,Date,Account,Amount,Currency,PaymentRef\n" + "".join(
        f"J{i}R,2026-05-0{i + 1},Donation Revenue,100,CAD,PAYD{i}\nJ{i}F,2026-05-0{i + 1},Processing Fees,3,CAD,PAYD{i}\n" for i in range(3))
    assert client.post("/api/workspaces", json={"name": "dupteach", "seed": "empty"}).status_code == 200
    h = H("dupteach")
    files = [("files", (n, c.encode(), "text/csv")) for n, c in (("g.csv", G), ("s.csv", S), ("b.csv", B), ("l.csv", L))]
    client.post("/api/imports", headers=h, params={"actor": "Sam Patel", "run": 1}, files=files)
    st = lambda: {c["case_key"]: c["status"] for c in client.get("/api/cases", headers=h, params={"state": "", "limit": 50}).json()["items"]}
    assert st()["REF:PAYD0"] == st()["REF:PAYD1"] == st()["REF:PAYD2"] == "DUPLICATE"
    cid = next(c["id"] for c in client.get("/api/cases", headers=h, params={"q": "PAYD0", "state": ""}).json()["items"])
    r = client.post(f"/api/cases/{cid}/review", headers=h, json={"action": "accept", "reviewer": "Sam Patel", "teach": True}).json()
    assert r["applied"] and "repeats identical rows" in r["applied"][0]
    after = st()
    assert after["REF:PAYD1"].startswith("MATCHED")      # the other identical repeat is cleared
    assert after["REF:PAYD2"] == "DUPLICATE"             # a second gift record is never auto-cleared


def test_search_ignores_formatting_and_finds_linked_records():
    """'PAY-9013', 'pay 9013', a bank ID or an amount all find the item and its records - including decided ones."""
    h = H("sample")
    for q in ("PAY-9013", "pay 9013", "PAY9013", "B7013", "S5013"):
        assert any(c["case_key"] == "REF:PAY9013" for c in client.get("/api/cases", headers=h, params={"q": q, "state": ""}).json()["items"]), q
    r = client.get("/api/records", headers=h, params={"source": "gift", "q": "pay-9013"}).json()
    assert r["total"] == 1 and r["counts"]["proc"] >= 1 and r["counts"]["bank"] == 1
    assert client.get("/api/records", headers=h, params={"source": "bank", "q": "194"}).json()["total"] >= 1


def test_stock_gift_demo_day1_teach_day2(tmp_path):
    """Gifts of shares stay 'Stock Gift - Pending Bank' until the sale proceeds arrive, then match at any price;
    FX is taught once; late deposits clear on day 2; the bank reconciles to $0 after each step."""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_stock_demo.py"), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "Day1_Sources.xlsx").exists() and (tmp_path / "Day2_Sources.xlsx").exists()
