"""Click through every page in light and dark mode; fail on any browser error. Also makes one real decision."""
import json, sys, urllib.request
from playwright.sync_api import sync_playwright

B = "http://127.0.0.1:8000"
def get(p, ws):
    r = urllib.request.Request(B + p, headers={"X-Workspace": ws})
    return json.loads(urllib.request.urlopen(r).read())

ws = "synthetic"
ids = {s: get(f"/api/cases?status={s}&limit=1", ws)["items"][0]["id"] for s in ("REFUND", "AMBIGUOUS", "MATCHED", "PAYOUT_VARIANCE", "FX")}
pages = [("/", "Good"), ("/queue", "Review queue"), ("/queue?route=exception", "Exceptions"), ("/schedules", "Schedules"),
         ("/data", "Files & runs"), ("/summary", "Audit report"), ("/rules", "Your rules, in plain words"), ("/audit", "Tamper-proof"),
         ("/how", "How it works"), ("/diagrams", "See it in motion"), ("/records", "All records"),
         ("/risk", "Risk & fraud"), ("/donors", "Donors"), ("/present", "A day with the assistant")]
pages += [(f"/case/{i}", "What to do") for i in ids.values()]
errors, shots = [], 0
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    for theme in ("light", "dark"):
        for view in ("simple", "detailed"):
            ctx = br.new_context(viewport={"width": 1500, "height": 950})
            ctx.add_init_script(f"localStorage.setItem('ws','{ws}'); localStorage.setItem('theme','{theme}'); localStorage.setItem('view','{view}'); localStorage.setItem('user','Sam Patel'); localStorage.setItem('tourDone','1');")
            pg = ctx.new_page()
            pg.on("console", lambda m: m.type == "error" and errors.append(f"[{theme}/{view}] console: {m.text}"))
            pg.on("pageerror", lambda e: errors.append(f"[{theme}/{view}] pageerror: {e}"))
            for path, text in pages:
                pg.goto(B + path)
                try:
                    pg.wait_for_selector(f"text={text}", timeout=8000)
                except Exception:
                    errors.append(f"[{theme}/{view}] {path}: missing '{text}'")
                pg.wait_for_timeout(250)
                if view == "simple" and path in ("/audit", "/risk", "/donors", f"/case/{ids['MATCHED']}"):
                    pg.screenshot(path=f"/tmp/shots/{theme}_{path.strip('/').replace('/', '_') or 'home'}.png", full_page=True); shots += 1
            ctx.close()
    # one real decision through the UI
    ctx = br.new_context(viewport={"width": 1500, "height": 950})
    ctx.add_init_script(f"localStorage.setItem('ws','{ws}'); localStorage.setItem('user','Alex Rivera'); localStorage.setItem('tourDone','1');")
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(f"[decision] pageerror: {e}"))
    pg.goto(f"{B}/case/{ids['MATCHED']}")
    pg.wait_for_selector("text=What to do")
    pg.fill("textarea", "Checked in the UI smoke test")
    pg.click("button:has-text(\"Record decision\")")
    try:
        pg.wait_for_selector("text=Decision recorded", timeout=8000)
    except Exception:
        errors.append("[decision] no confirmation toast")
    br.close()
print("\n".join(errors) if errors else f"UI smoke test passed: {len(pages)} pages x 4 (light/dark x simple/detailed), plus a real decision.")
sys.exit(1 if errors else 0)
