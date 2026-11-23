import sys, time; sys.path.insert(0, "backend")
from pathlib import Path
from app import db, importer, synth
from app.engine import reconcile
from app.engine.evaluate import evaluate
n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
t = time.time()
out = synth.generate(n, out_dir=Path("data/synthetic"))
print("generated", out["assumptions"], f"{time.time()-t:.1f}s")
p = db.ws_path("t2"); p.unlink(missing_ok=True)
conn = db.connect("t2", create=True)
t = time.time()
importer.import_file(conn, Path(f"data/synthetic/synthetic_202609_{n}.xlsx"))
print(f"import {time.time()-t:.1f}s")
v, params = reconcile.active_ruleset(conn)
t = time.time()
res = reconcile.run_engine(conn, params)
print(f"engine {time.time()-t:.1f}s cases={len(res['cases'])}")
ev = evaluate(conn, res["cases"])
print({k: ev[k] for k in ("n","status_accuracy","link_accuracy","full_accuracy","exception_recall","effects")})
print("bridge", res["stats"]["bridge"]["unexplained"], res["stats"]["by_route"])
from collections import Counter
print(Counter((m["expected"], m["got"]) for m in ev["mismatches"]).most_common(40))
for m in ev["mismatches"][:25]:
    print(m["scenario"], m["donation_id"], m["expected"], m["got"], m["case_key"], "P", m["expected_processor"], m["got_processor"], "D", m["expected_deposit"], m["got_deposit"])
