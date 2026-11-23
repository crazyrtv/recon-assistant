"""Two-file demo: day 1 (gifts incl. stock and FX), then day 2 (the money arrives, incl. the share sales).

    .venv/bin/python scripts/make_stock_demo.py        -> data/stock_demo/ (checks every step against the engine)
"""
import json, os, sys, tempfile
from pathlib import Path
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "stock_demo"
fee = lambda a: round(a * 0.03, 2)
D1 = {"Donations": [], "Processor": [], "Bank": [], "GL": []}
D2 = {"Bank": [], "GL": []}
HEAD = {"Donations": ["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"],
        "Processor": ["TxnID", "Processor", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type"],
        "Bank": ["DepositID", "Date", "Amount", "Currency", "PaymentRef", "Description"],
        "GL": ["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef"]}
STEPS = []   # (key, what, after day 1, after teaching, after day 2)


def card(n, d, amt, donor, bank_day=None, day2=False, ccy="CAD", rate=1.0):
    ref = f"PAY{n}"
    D1["Donations"].append([f"G{n}", d, donor, amt, ccy, "Fundraise Up", ref])
    f = fee(amt); net = round(amt - f, 2)
    D1["Processor"].append([f"S{n}", "Stripe", d, amt, f, net, ccy, ref, "Charge"])
    if bank_day:
        (D2 if day2 else D1)["Bank"].append([f"B{n}", bank_day, round(net * rate, 2), "CAD", ref, "STRIPE PAYMENT"])
    D1["GL"].append([f"J{n}R", d, "Donation Revenue", amt, ccy, ref]); D1["GL"].append([f"J{n}F", d, "Processing Fees", f, ccy, ref])


def stock(n, d, fmv, donor, sold_day, proceeds, shares, ticker):
    ref = f"STK-{n}"
    D1["Donations"].append([f"G{n}", d, donor, fmv, "CAD", "Stock", ref])
    D1["GL"].append([f"J{n}R", d, "Donation Revenue", fmv, "CAD", ref])
    D2["Bank"].append([f"B{n}", sold_day, proceeds, "CAD", "", f"RBC DS SALE OF DONATED SHARES {shares} {ticker} {ref}"])
    D2["GL"].append([f"J{n}G", sold_day, "Gain/Loss on Sale of Securities", round(proceeds - fmv, 2), "CAD", ref])


# day 1 - bank data runs to 10 Nov
card(601, "2026-11-02", 60.0, "Avery Tremblay", "2026-11-03");            STEPS.append(("REF:PAY601", "Clean $60 Stripe gift", "Matched", "Matched", "Matched"))
card(602, "2026-11-02", 1200.0, "Harper Nakamura", "2026-11-03");         STEPS.append(("REF:PAY602", "Clean $1,200 gift", "Matched", "Matched", "Matched"))
card(603, "2026-11-03", 90.0, "Kai Moreau", "2026-11-06");                STEPS.append(("REF:PAY603", "Money arrived 3 days later", "Matched - Timing Difference", "Matched - Timing Difference", "Matched - Timing Difference"))
for i, (amt, donor) in enumerate(((100.0, "Eleanor Hughes"), (150.0, "Oliver Bennett"), (80.0, "Imogen Clarke"))):
    card(610 + i, f"2026-11-0{4 + i}", amt, donor, f"2026-11-0{5 + i}", ccy="GBP", rate=1.72)
STEPS.append(("REF:PAY610", "UK gift in GBP, no rate file - teach this one", "Manual Review - FX", "Matched", "Matched"))
STEPS.append(("REF:PAY611", "Second GBP gift at the same rate", "Manual Review - FX", "Matched", "Matched"))
stock(1001, "2026-11-03", 4250.00, "Margaret Okafor", "2026-11-14", 4512.30, 50, "RY")
STEPS.append(("REF:STK1001", "50 shares (C$4,250 on the gift date)", "Stock Gift - Pending Bank", "Stock Gift - Pending Bank", "Matched"))
stock(1002, "2026-11-06", 380.00, "Daniel Fitzgerald", "2026-11-13", 361.55, 5, "TD")
STEPS.append(("REF:STK1002", "5 shares (C$380 on the gift date), sold at a small loss", "Stock Gift - Pending Bank", "Stock Gift - Pending Bank", "Matched"))
card(620, "2026-11-09", 75.0, "Tatum Gallagher", "2026-11-11", day2=True); STEPS.append(("REF:PAY620", "Given 9 Nov - deposit lands 11 Nov (day 2)", "In Transit / Not Yet Due", "In Transit / Not Yet Due", "Matched"))
card(621, "2026-11-10", 800.0, "Noor Haddad", "2026-11-12", day2=True);    STEPS.append(("REF:PAY621", "Given 10 Nov - deposit lands 12 Nov (day 2)", "In Transit / Not Yet Due", "In Transit / Not Yet Due", "Matched"))
card(622, "2026-11-02", 120.0, "Elliot Dubois", "2026-11-11", day2=True);  STEPS.append(("REF:PAY622", "Given 2 Nov - money missing on day 1, arrives 11 Nov", "Missing Deposit", "Missing Deposit", "Matched - Timing Difference"))
D1["Donations"].append(["G699", "2026-11-10", "Blake Fontaine", 40.0, "CAD", "Cheque", "CHQ-4499"])   # sets the day-1 cut-off to 10 Nov
D1["Bank"].append(["B699", "2026-11-10", 40.0, "CAD", "", "MOBILE DEPOSIT CHQ#4499"]); D1["GL"].append(["J699R", "2026-11-10", "Donation Revenue", 40.0, "CAD", "CHQ-4499"])
D2["Bank"].append(["B698", "2026-11-17", 25.0, "CAD", "", "MOBILE DEPOSIT CHQ#4498"])               # day 2 runs to 17 Nov
D2["GL"].append(["J698R", "2026-11-17", "Donation Revenue", 25.0, "CAD", "CHQ-4498"])
D2_GIFTS = [["G698", "2026-11-17", "Rowan Ibarra", 25.0, "CAD", "Cheque", "CHQ-4498"]]


def write(path: Path, sheets: dict):
    wb = Workbook(); first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(name); first = False
        ws.title = name; ws.append(HEAD[name])
        for r in rows:
            ws.append(r)
    wb.save(path)


def verify(day1: Path, day2: Path) -> dict:
    os.environ.update(RECON_WORKSPACES=tempfile.mkdtemp(), RECON_SCHEDULER="0", RECON_LOG_FILE="", RECON_LOG_LEVEL="ERROR", RECON_AI_SESSION="0")
    sys.path.insert(0, str(ROOT / "backend"))
    from app import db, importer, service
    from app.engine.statuses import STATUSES
    service.TEAM_MODE = False
    conn = db.connect("stock", create=True)
    snap = lambda: {r["case_key"]: (STATUSES[r["status"]]["label"], r["route"]) for r in
                    db.rows(conn, "SELECT case_key, status, route FROM recon_case WHERE run_id=?", (service.latest_run_id(conn),))}
    gap = lambda: service.overview(conn)["stats"]["bridge"]["unexplained"]
    importer.import_file(conn, day1, "demo"); service.run(conn, "demo")
    out = {"day1": snap()}
    assert abs(gap()) < 0.005, f"day 1 bank does not reconcile: {gap()}"
    cid = db.one(conn, "SELECT id FROM recon_case WHERE case_key='REF:PAY610' AND run_id=?", (service.latest_run_id(conn),))["id"]
    out["learned"] = service.review(conn, cid, {"action": "accept", "reviewer": service.SOLO, "reason": "Rate checked against Bank of Canada", "teach": True})["applied"]
    out["taught"] = snap()
    importer.import_file(conn, day2, "demo"); service.run(conn, "demo")
    out["day2"] = snap()
    assert abs(gap()) < 0.005, f"day 2 bank does not reconcile: {gap()}"
    return out


ROUTE = {"bulk": "one-click", "signoff": "sign off", "exception": "investigate"}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    D2["Donations"] = D2_GIFTS
    day1, day2 = OUT / "Day1_Sources.xlsx", OUT / "Day2_Sources.xlsx"
    write(day1, D1); write(day2, {"Donations": D2["Donations"], "Bank": D2["Bank"], "GL": D2["GL"]})
    r = verify(day1, day2)
    bad = []
    for key, what, a, b, c in STEPS:
        for phase, want in (("day1", a), ("taught", b), ("day2", c)):
            got = r[phase].get(key, ("-",))[0]
            if got != want:
                bad.append((key, phase, want, got))
    for x in bad:
        print("MISMATCH", x)
    if bad:
        sys.exit(1)
    rows = ["| Look for | What it is | After day 1 | After teaching PAY610 | After day 2 |", "|---|---|---|---|---|"]
    for key, what, a, b, c in STEPS:
        k = key.replace("REF:", "")
        pile = lambda ph: ROUTE.get(r[ph][key][1], r[ph][key][1])
        rows.append(f"| `{k}` | {what} | {a} ({pile('day1')}) | {b} ({pile('taught')}) | **{c}** ({pile('day2')}) |")
    (OUT / "DEMO_GUIDE.md").write_text("\n".join([
        "# Stock gifts and late money - two-file demo", "",
        "## Steps",
        "1. **+ New** → create an empty workspace.",
        "2. **Files & runs** → drop `Day1_Sources.xlsx`. Bank data runs to 10 Nov.",
        "   - Clean gifts are **Matched**: small ones go to *one click*, the $1,200 one to *sign off*.",
        "   - The two gifts of shares are **Stock Gift - Pending Bank**: receipted at fair market value, not sold yet.",
        "   - Gifts from 9-10 Nov are **In Transit** (not due yet); `PAY622` is a **Missing Deposit**.",
        "   - The three GBP gifts are **Manual Review - FX** (no rate file).",
        "3. Open `PAY610` → **Ask AI** (optional) → **Confirm** with **Teach** ticked. The GBP rate 1.72 is learned and applied: `PAY611` and `PAY612` turn **Matched**.",
        "4. Drop `Day2_Sources.xlsx`: only bank and ledger lines - the broker's share-sale deposits and the late Stripe deposits. Bank data now runs to 17 Nov.",
        "   - `STK1001` and `STK1002` turn **Matched** at whatever price the shares sold for. The gain / loss is shown and checked against the ledger.",
        "   - `PAY620`, `PAY621` and the late `PAY622` turn **Matched**.",
        "5. **Audit report**: the bank still reconciles to $0.00, with lines for the shares and their gain / loss.", "",
        "## What happens to each item", "", *rows, "",
        f"Learned in step 3: {', '.join(r['learned'])}.", "",
        "*Generated and checked against the engine by `scripts/make_stock_demo.py`.*", ""]))
    print(f"{len(STEPS)} items checked across day 1 → teach → day 2 -> {OUT}")
