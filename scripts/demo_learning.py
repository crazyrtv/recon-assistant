"""Drive the learning loop through the API: reviewers teach, an approver signs off."""
import sys, httpx
B = "http://127.0.0.1:8000"
ws = sys.argv[1] if len(sys.argv) > 1 else "learning-demo"
c = httpx.Client(base_url=B, headers={"X-Workspace": ws}, timeout=300)
if ws not in [w["name"] for w in c.get("/api/workspaces").json()]:
    print(c.post("/api/workspaces", json={"name": ws, "seed": "synthetic", "size": 3000}).status_code)
def teach(params, reason, action="accept", final=None, n=4):
    items = c.get("/api/cases", params={**params, "limit": n}).json()["items"]
    for it in items:
        r = c.post(f"/api/cases/{it['id']}/review", json={"action": action, "final_status": final, "reviewer": "Alex Rivera",
                                                         "reason": reason, "teach": True, "review_seconds": 40})
        print(it["case_key"], r.status_code, r.json().get("proposals"))
teach({"flag": "unusual_lag"}, "Stripe holds weekend payouts - 5 days is normal for us")
teach({"status": "FEE_ANOMALY"}, "International card surcharge 3.5% per Stripe pricing", action="correct", final="MATCHED")
teach({"q": "PAY", "status": "MATCHED", "route": "signoff", "sort": "confidence", "order": "asc"}, "Bank shows our FUP reference format", n=6)
props = c.get("/api/rules").json()["proposals"]
for p in props:
    print(p["id"], p["status"], p["title"], p["patch"])
