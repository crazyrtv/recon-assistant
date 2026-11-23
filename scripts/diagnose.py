import sys, tempfile, os
from pathlib import Path
os.environ["RECON_WORKSPACES"] = tempfile.mkdtemp()
sys.path.insert(0, "backend")
from collections import Counter
from app import db, importer, synth
from app.engine import reconcile
from app.engine.evaluate import evaluate
n, seed = int(sys.argv[1]), int(sys.argv[2])
out = Path(tempfile.mkdtemp()); synth.generate(n, seed=seed, out_dir=out)
conn = db.connect("d", create=True); importer.import_file(conn, out / f"synthetic_202609_{n}.xlsx")
v, p = reconcile.active_ruleset(conn); res = reconcile.run_engine(conn, p); ev = evaluate(conn, res["cases"])
print(Counter((m["scenario"], m["expected"], m["got"]) for m in ev["mismatches"]).most_common(15))
for m in ev["mismatches"][:6]: print(m["scenario"], m["donation_id"], m["case_key"], m["expected_deposit"], m["got_deposit"])
