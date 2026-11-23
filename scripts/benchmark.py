"""Scale test: generate synthetic months at several volumes, reconcile, record time, routing mix and accuracy."""
import json, platform, sys, tempfile, time, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["RECON_WORKSPACES"] = tempfile.mkdtemp(prefix="bench-")
sys.path.insert(0, str(ROOT / "backend"))
from collections import Counter
from app import db, importer, synth
from app.engine import reconcile
from app.engine.evaluate import evaluate

rows = []
for n in [int(x) for x in (sys.argv[1:] or ["1000", "3000", "10000", "25000"])]:
    out = Path(tempfile.mkdtemp())
    t0 = time.time(); synth.generate(n, seed=21, out_dir=out); tg = time.time() - t0
    conn = db.connect(f"b{n}", create=True)
    t0 = time.time(); importer.import_file(conn, out / f"synthetic_202609_{n}.xlsx"); ti = time.time() - t0
    v, params = reconcile.active_ruleset(conn)
    t0 = time.time(); res = reconcile.run_engine(conn, params); te = time.time() - t0
    ev = evaluate(conn, res["cases"])
    pay = [c for c in res["cases"] if not c["case_key"].startswith(("PAYOUT:", "BATCH:"))]
    r = Counter(c["route"] for c in pay)
    row = {"gifts": n, "cases": len(res["cases"]), "generate_s": round(tg, 1), "import_s": round(ti, 1), "engine_s": round(te, 2),
           "bulk_share": round(r["bulk"] / len(pay), 4), "signoff_share": round(r["signoff"] / len(pay), 4),
           "exception_share": round(r["exception"] / len(pay), 4), "full_accuracy": ev["full_accuracy"],
           "exception_recall": ev["exception_recall"], "false_matches": ev["effects"].get("false_match_n", 0),
           "missed_matches": ev["effects"].get("missed_match_n", 0), "bridge_unexplained": res["stats"]["bridge"]["unexplained"]}
    print(row, flush=True)
    rows.append(row)
data = {"machine": f"{platform.machine()} · Python {platform.python_version()}", "seed": 21, "rows": rows}
(ROOT / "data" / "benchmarks.json").write_text(json.dumps(data, indent=1))
