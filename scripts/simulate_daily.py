"""Simulate three days of uploads into a workspace's inbox, each picked up by the daily schedule."""
import sys, httpx
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import scheduler, synth

ws = sys.argv[1] if len(sys.argv) > 1 else "daily-demo"
c = httpx.Client(base_url="http://127.0.0.1:8000", headers={"X-Workspace": ws}, timeout=600)
if ws not in [w["name"] for w in c.get("/api/workspaces").json()]:
    c.post("/api/workspaces", json={"name": ws, "seed": "empty"}).raise_for_status()
sid = c.get("/api/schedules").json()["schedules"][0]["id"]
data = synth.generate(3000, seed=7)
for cut, sl in synth.daily_slices(data):
    synth.write_slice(sl, scheduler.inbox_dir(ws), f"daily_exports_as_of_{cut}.xlsx")
    r = c.post(f"/api/schedules/{sid}/run", params={"by": "scheduler (demo)"}).json()
    print(cut, "run", r["run_id"], "imported", [i.get("file") for i in r["imported"]], r["digest"])
