"""Import the 4 demo days one at a time (like a user would) and show what each story looks like."""
import json, os, sys, tempfile
from collections import Counter
from pathlib import Path
os.environ["RECON_WORKSPACES"] = tempfile.mkdtemp(); os.environ["RECON_INBOX"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import db, importer, service
from app.engine import reconcile
from app.engine.statuses import STATUSES
ROUTE_TXT = {"bulk": "approve in one click", "signoff": "sign off", "exception": "investigate"}

base = ROOT / "data" / "demo_days"
stories = json.loads((base / "stories.json").read_text())
conn = db.connect("verify", create=True)
reconcile.active_ruleset(conn)
out = {}
lines = []
for day in sorted(p for p in base.iterdir() if p.is_dir()):
    res = [importer.import_file(conn, f, "test") for f in sorted(day.glob("*.csv"))]
    r = service.run(conn, "test", "upload")
    rid = r["run_id"]
    cases = {c["case_key"]: c for c in db.rows(conn, "SELECT * FROM recon_case WHERE run_id=?", (rid,))}
    seen = sum(s["rows_already_seen"] for x in res for s in x["sheets"])
    upd = sum(s.get("rows_updated", 0) for x in res for s in x["sheets"])
    lines.append(f"\n## {day.name.replace('_', ' - ')}\n\nDrop these 4 files, then reconcile. Bank data now runs to **{db.one(conn, 'SELECT as_of FROM run WHERE id=?', (rid,))['as_of']}**. "
                 f"New to look at: **{r['digest']['new_exceptions']}**, resolved since yesterday: **{r['digest']['resolved']}**"
                 + (f", rows already imported (ignored): **{seen}**" if seen else "") + (f", corrected rows that replaced old ones: **{upd}**" if upd else "") + ".\n")
    lines.append("| What happens | You should see |\n|---|---|")
    print(f"\n=== {day.name}: run #{rid}  as_of={db.one(conn, 'SELECT as_of FROM run WHERE id=?', (rid,))['as_of']}  "
          f"new={r['digest']['new_exceptions']} resolved={r['digest']['resolved']}  rows already seen={seen} updated={upd}")
    print("   ", dict(Counter(STATUSES[c["status"]]["label"] for c in cases.values())))
    for s in stories:
        k = s["key"]
        if k in cases:
            c = cases[k]
            print(f"    {s['title'][:62]:<62} -> {STATUSES[c['status']]['label']} [{c['route']}, {c['band']}]")
            lines.append(f"| {s['title']} (`{k.replace('REF:', '')}`) | **{STATUSES[c['status']]['label']}** · {ROUTE_TXT[c['route']]} |")
            out.setdefault(k, {})[day.name] = c["status"]
        elif k == "card-testing":
            ct = [c for c in cases.values() if c["donor"] == "Donor 66666"]
            if ct:
                print(f"    {s['title'][:62]:<62} -> {Counter(STATUSES[c['status']]['label'] + '/' + c['route'] for c in ct)}")
                lines.append(f"| {s['title']} (Donor 66666) | **{STATUSES[ct[0]['status']]['label']}** · {ROUTE_TXT[ct[0]['route']]} |")
                out.setdefault(k, {})[day.name] = ct[0]["status"]
        elif k == "interest":
            u = [c for c in cases.values() if c["status"] == "UNIDENTIFIED_DEPOSIT"]
            if u:
                print(f"    {s['title'][:62]:<62} -> Unidentified Deposit x{len(u)}")
                lines.append(f"| {s['title']} | **Unidentified Deposit** · investigate |")
                out.setdefault(k, {})[day.name] = "UNIDENTIFIED_DEPOSIT"
    ordinary = [c for c in cases.values() if c["donor"].startswith("Donor 10")]
    lines.append(f"| Ordinary online gifts so far ({len(ordinary)}) | " + ", ".join(f"{n} {STATUSES[k2]['label']}" for k2, n in Counter(c['status'] for c in ordinary).items()) + " |")

head = """# The 4-day demo: what to expect

Each day folder holds the day's own exports: donations (Fundraise Up), processor (Stripe), bank statement and general ledger.

**How to run it**
1. In the app, click **+** next to the workspace picker, choose **Empty**, and name it e.g. `my-4-days`.
2. Go to **Upload files**, keep *Reconcile straight after uploading* ticked, and drop the 4 files from **Day 1**.
3. Look at **Today** and the **Review queue**. Then do the same with Day 2, Day 3 and Day 4.
   (Or copy each day's files into the workspace inbox and press **Run now**, as the daily schedule would.)
4. Try re-uploading a day you already loaded: nothing is counted twice.

Gifts given today show as **Not yet due** until the next day's bank file shows the money. That's normal.
"""
(base / "WHAT_TO_EXPECT.md").write_text(head + "\n".join(lines) + "\n")
(base / "expected.json").write_text(json.dumps(out, indent=1))
print("wrote", base / "WHAT_TO_EXPECT.md")
