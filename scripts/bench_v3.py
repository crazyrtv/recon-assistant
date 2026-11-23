"""Run the A1 benchmark v3 suites through the engine in throw-away workspaces and summarise per payout.

    .venv/bin/python scripts/bench_v3.py ~/Downloads/benchmark-vx/inputs [suite ...]

Inputs only (no answer key): prints outcome counts and, per payout, the engine's disposition in the
benchmark's vocabulary (AUTO_MATCH / REVIEW / PENDING / INVALID), so families can be inspected.
"""
import json, os, sys, tempfile
from collections import Counter
from pathlib import Path

os.environ.setdefault("RECON_WORKSPACES", tempfile.mkdtemp(prefix="bv3-"))
os.environ["RECON_SCHEDULER"] = "0"; os.environ["RECON_LOG_FILE"] = ""; os.environ.setdefault("RECON_LOG_LEVEL", "WARNING")
os.environ["RECON_AI_SESSION"] = "0"; os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db, importer, service  # noqa: E402

DISP = {"matched": "AUTO_MATCH", "reconciling": "PENDING"}


def disposition(c):
    if c["status"] == "INVALID_DATA":
        return "INVALID"
    if c["category"] == "matched":
        return "AUTO_MATCH"
    if c["status"] == "IN_TRANSIT":
        return "PENDING"
    return "REVIEW"


def run_suite(folder: Path) -> dict:
    """One disposition per payout (the benchmark's unit): the payout's own item if it has one (batch payouts),
    otherwise the payment item holding its bank deposit; with no deposit, the items of its charges."""
    import csv
    name = "bv3_" + folder.name
    conn = db.connect(name, create=True)
    importer.import_file(conn, folder / "Sources.xlsx", "bench")
    service.run(conn, "bench")
    rid = service.latest_run_id(conn)
    cases = {c["id"]: c for c in db.rows(conn, "SELECT id, case_key, status, category, route FROM recon_case WHERE run_id=?", (rid,))}
    by_key = {c["case_key"]: c for c in cases.values()}
    by_uid = {}
    for l in db.rows(conn, "SELECT uid, case_id FROM case_link WHERE run_id=?", (rid,)):
        by_uid.setdefault(l["uid"], set()).add(l["case_id"])
    rank = {"INVALID": 0, "REVIEW": 1, "PENDING": 2, "AUTO_MATCH": 3}
    pays = list(csv.DictReader(open(folder / "Payouts.csv", newline="")))
    items = {}
    for i in csv.DictReader(open(folder / "PayoutItems.csv", newline="")):
        items.setdefault(i["PayoutID"], []).append(i["StripeID"])
    bank = {}
    for b in csv.DictReader(open(folder / "Bank.csv", newline="")):
        bank.setdefault(b["PayoutID"], []).append(b["DepositID"])
    out, per = Counter(), {}
    for p in pays:
        pid = p["PayoutID"]
        if f"PAYOUT:{pid.upper()}" in by_key:
            members = {cid for s_ in items.get(pid, []) for u, ids in by_uid.items() if u.startswith(f"proc:{s_}#") for cid in ids}
            cs = [by_key[f"PAYOUT:{pid.upper()}"]] + [cases[i] for i in members if i in cases]
        else:
            uids = [f"bank:{d}#" for d in bank.get(pid, [])] or [f"proc:{s_}#" for s_ in items.get(pid, [])]
            cs = [cases[i] for u, ids in by_uid.items() if any(u.startswith(x) for x in uids) for i in ids if i in cases]
        d = min((disposition(c) for c in cs), key=rank.get) if cs else "REVIEW"
        per[pid] = (d, sorted({c["status"] for c in cs}))
        out[d] += 1
    allc = list(cases.values())
    res = {"suite": folder.name, "payouts": len(pays), "disposition": out, "cases": len(allc), "status": Counter(c["status"] for c in allc), "per": per}
    conn.close()
    return res


if __name__ == "__main__":
    root = Path(sys.argv[1]).expanduser()
    suites = sys.argv[2:] or [p.name for p in sorted(root.iterdir()) if (p / "Sources.xlsx").exists()]
    for s in suites:
        r = run_suite(root / s)
        print(f"{r['suite']:<22} payouts {r['payouts']:>5}  {dict(r['disposition'])}")
        print("    by outcome:", dict(Counter(tuple(v[1]) for v in r["per"].values() if v[0] != "AUTO_MATCH").most_common(8)))
