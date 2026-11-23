import sys; sys.path.insert(0, "backend")
from pathlib import Path
from app import db, importer
from app.engine import reconcile
conn = db.connect("t1", create=True)
print(importer.import_file(conn, Path("data/sample/A1 Sample Data.xlsx")))
print("reimport:", [ (s['sheet'], s.get('rows_new'), s.get('rows_already_seen')) for s in importer.import_file(conn, Path("data/sample/A1 Sample Data.xlsx"))["sheets"]])
v, params = reconcile.active_ruleset(conn)
res = reconcile.run_engine(conn, params)
for c in sorted(res["cases"], key=lambda c: c["case_key"]):
    print(f'{c["case_key"]:<22} {c["status"]:<16} {c["route"]:<9} {c["confidence"]:.2f} {[l["uid"] for l in c["links"]]}')
print(res["stats"]["bridge"])
