import sys, tempfile, os
from pathlib import Path
os.environ["RECON_WORKSPACES"] = tempfile.mkdtemp()
sys.path.insert(0, "backend")
from app import db, importer, synth
from app.engine import reconcile, records, matcher
import app.engine.matcher as M
n, seed, bid = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
out = Path(tempfile.mkdtemp()); synth.generate(n, seed=seed, out_dir=out)
conn = db.connect("d", create=True); importer.import_file(conn, out / f"synthetic_202609_{n}.xlsx")
v, p = reconcile.active_ruleset(conn); recs = records.load(conn, p)
b = next(x for x in recs["bank"] if x.nid == bid); print(b.date, b.amount, b.description)
orig = M._find_batch
def spy(bb, chains, params):
    if bb.nid == bid:
        from collections import defaultdict
        bd = defaultdict(list)
        for c in M._unpaid(chains):
            if c.processor() == "Stripe":
                lag = (bb.date - c.first_date()).days
                if 0 <= lag <= 6: bd[c.first_date()].append(round(c.expected_net, 2))
        for d in sorted(bd): print(" ", d, len(bd[d]), round(sum(bd[d]), 2), sorted(bd[d])[:8])
    return orig(bb, chains, params)
M._find_batch = spy
M.build_chains(recs, p, [])
