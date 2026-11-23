"""One small workbook that shows every outcome the assistant knows, for a team demo.

    .venv/bin/python scripts/make_team_demo.py            -> data/team_demo/ (+ checks every case lands where the guide says)

Sheets: Donations, Processor, Bank, GL, Payouts, PayoutItems, FXRates. Bank data runs 1-16 Oct 2026.
"""
import json, os, sys, tempfile
from pathlib import Path
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "team_demo"
D, P, B, G, PO, PI, FX = [], [], [], [], [], [], []
CASES = []   # (key, group, what it is, expected outcome, what to show / do)
fee = lambda a, pct=0.03: round(a * pct, 2)


def case(key, group, what, expect, show):
    CASES.append({"key": key, "group": group, "what": what, "expect": expect, "show": show})


def gift(gid, d, amt, ref, donor, ch="Fundraise Up", ccy="CAD"):
    D.append([gid, d, donor, amt, ccy, ch, ref])


def charge(tid, d, gross, ref, f=None, ccy="CAD", typ="Charge", proc="Stripe", net=None):
    f = fee(gross) if f is None else f
    P.append([tid, proc, d, gross, f, round(gross - f, 2) if net is None else net, ccy, ref, typ])
    return round(gross - f, 2) if net is None else net


def dep(bid, d, amt, ref="", desc="STRIPE PAYMENT", ccy="CAD", payout=""):
    B.append([bid, d, amt if isinstance(amt, str) else round(amt, 2), ccy, ref, desc, payout])


def gl(j, d, ref, rev, f=0.0, refund=0.0, ccy="CAD", payout=""):
    G.append([j + "R", d, "Donation Revenue", rev, ccy, ref, payout])
    if f:
        G.append([j + "F", d, "Processing Fees", f, ccy, ref, payout])
    if refund:
        G.append([j + "X", d, "Donation Refunds", -refund, ccy, ref, payout])


def simple(n, d, amt, donor, lag=1, f=None, **kw):
    ref = f"PAY{n}"
    gift(f"G{n}", d, amt, ref, donor)
    net = charge(f"S{n}", d, amt, ref, f=f)
    day = f"2026-10-{int(d[-2:]) + lag:02d}"
    dep(f"B{n}", day, net + kw.get("bank_delta", 0.0), ref)
    gl(f"J{n}", d, ref, kw.get("gl_rev", amt), f if f is not None else fee(amt))
    return ref


# ------------------------------------------------------------------ 1. everyday matches
simple(201, "2026-10-01", 50.0, "Avery Tremblay");                 case("REF:PAY201", "Everyday", "Clean $50 Stripe gift", "Matched", "One-click pile (small, every check passed)")
simple(202, "2026-10-01", 750.0, "Harper Nakamura");               case("REF:PAY202", "Everyday", "Clean $750 gift", "Matched", "Sign-off pile: $500+ is always signed off individually")
simple(203, "2026-10-02", 100.0, "Kai Moreau", lag=3);             case("REF:PAY203", "Everyday", "Money arrived 3 days later", "Matched - Timing Difference", "Timeline shows the gap")
gift("G204", "2026-10-02", 300.0, "CHQ-4471", "Blake Fontaine", ch="Cheque"); dep("B204", "2026-10-03", 300.0, desc="MOBILE DEPOSIT CHQ#4471"); gl("J204", "2026-10-02", "CHQ-4471", 300.0)
case("REF:CHQ4471", "Everyday", "Cheque - number only in the bank description", "Matched", "Matched by 'reference in bank narrative'")

# ------------------------------------------------------------------ 2. something is missing
gift("G210", "2026-10-02", 80.0, "PAY210", "Elliot Dubois"); charge("S210", "2026-10-02", 80.0, "PAY210"); gl("J210", "2026-10-02", "PAY210", 80.0, 2.4)
case("REF:PAY210", "Missing", "Stripe charged, money never reached the bank", "Missing Deposit", "Dashed red bank box in the trace")
charge("S211", "2026-10-03", 60.0, "PAY211"); dep("B211", "2026-10-04", 58.2, "PAY211"); gl("J211", "2026-10-03", "PAY211", 60.0, 1.8)
case("REF:PAY211", "Missing", "Money arrived, nobody entered the gift", "Missing Donation", "Receipting risk: no donor record")
gift("G212", "2026-10-03", 45.0, "PAY212", "Rowan Ibarra"); dep("B212", "2026-10-04", 43.65, "PAY212"); gl("J212", "2026-10-03", "PAY212", 45.0, 1.35)
case("REF:PAY212", "Missing", "Gift and deposit, but no Stripe record", "Missing Processor Record", "Ask for the processor export")
dep("B213", "2026-10-05", 12.34, desc="INTEREST PAID")
case("ORPHAN:bank:B213#1", "Missing", "Bank interest - not a donation", "Unidentified Deposit", "Ask AI: it recognises bank interest")
gift("G214", "2026-10-16", 75.0, "PAY214", "Tatum Gallagher"); charge("S214", "2026-10-16", 75.0, "PAY214"); gl("J214", "2026-10-16", "PAY214", 75.0, 2.25)
case("REF:PAY214", "Missing", "Given on the last day of bank data", "In Transit / Not Yet Due", "Nothing to do - matches when tomorrow's bank file arrives")

# ------------------------------------------------------------------ 3. amounts disagree
simple(220, "2026-10-04", 250.0, "Wren Esposito", gl_rev=25.0);    case("REF:PAY220", "Amounts", "Ledger posted $25 instead of $250", "GL Posting Issue", "'What to do' names the fix: +$225.00")
gift("G221", "2026-10-04", 125.0, "PAY221", "Sasha Castellano"); n = charge("S221", "2026-10-04", 152.0, "PAY221"); dep("B221", "2026-10-05", n, "PAY221"); gl("J221", "2026-10-04", "PAY221", 152.0, 4.56)
case("REF:PAY221", "Amounts", "Gift keyed $125, card charged $152", "Amount Mismatch", "Hint: digits in a different order")
simple(222, "2026-10-05", 90.0, "Indigo Marsh", bank_delta=-0.50); case("REF:PAY222", "Amounts", "Bank deposit 50 cents short", "Deposit Variance", "Expected vs actual shown on the check")
simple(223, "2026-10-05", 64.0, "Cyrus Bell", bank_delta=0.01);   case("REF:PAY223", "Amounts", "Bank deposit one cent off", "Deposit Variance", "Exact to the cent - even 1 cent goes to a person")

# ------------------------------------------------------------------ 4. refunds, chargebacks, duplicates
gift("G230", "2026-10-06", 120.0, "PAY230", "Jules Lindqvist"); charge("S230", "2026-10-06", 120.0, "PAY230"); charge("R230", "2026-10-07", -20.0, "PAY230", f=0.0, typ="Refund")
dep("B230", "2026-10-08", 96.4, "PAY230"); gl("J230", "2026-10-06", "PAY230", 120.0, 3.6, refund=20.0)
case("REF:PAY230", "Refunds & duplicates", "$20 partial refund", "Manual Review - Refund", "Checklist: authorisation, ledger reversal, receipt")
gift("G231", "2026-10-03", 250.0, "PAY231", "Marlow Quinn"); charge("S231", "2026-10-03", 250.0, "PAY231"); charge("DP231", "2026-10-08", -250.0, "PAY231", f=15.0, typ="Dispute", net=-265.0)
dep("B231a", "2026-10-04", 242.5, "PAY231"); dep("B231b", "2026-10-09", -265.0, "PAY231", desc="STRIPE DISPUTE DEBIT"); gl("J231", "2026-10-03", "PAY231", 250.0, 7.5 + 15.0, refund=250.0)
case("REF:PAY231", "Refunds & duplicates", "Card holder disputed the gift (chargeback + $15 fee)", "Manual Review - Chargeback", "Evidence deadline and response steps")
simple(232, "2026-10-07", 40.0, "Morgan Bellamy"); P.append(list(P[-1]))
case("REF:PAY232", "Refunds & duplicates", "Same Stripe row exported twice", "Potential Duplicate", "Counted once; both rows shown")
simple(233, "2026-10-07", 100.0, "Ellis Novak"); simple(234, "2026-10-07", 100.0, "Ellis Novak")
case("REF:PAY234", "Refunds & duplicates", "Same donor charged $100 twice on one day", "Possible Double Charge", "Ask the donor before receipting both")

gift("G235", "2026-10-06", 25.0, "PAY235", "Avi Brennan", ch="PAD"); charge("S235", "2026-10-06", 25.0, "PAY235", f=0.25, proc="PAD")
dep("B235", "2026-10-08", 24.75, "PAY235", desc="PAD SETTLEMENT"); dep("B235R", "2026-10-12", -25.0, "PAY235", desc="PAD RETURN NSF PAY235"); gl("J235", "2026-10-06", "PAY235", 25.0, 0.25)
case("REF:PAY235", "Refunds & duplicates", "Monthly pre-authorised debit bounced (NSF)", "PAD Returned (NSF)", "Steps: contact donor, reverse ledger, hold receipt")

# ------------------------------------------------------------------ 5. judgement & risk
gift("G240", "2026-10-08", 120.0, "ETR-501", "Robert Okafor", ch="E-transfer"); gl("J240", "2026-10-08", "ETR-501", 120.0)
gift("G241", "2026-10-08", 120.0, "ETR-502", "Rosa Okafor", ch="E-transfer"); gl("J241", "2026-10-08", "ETR-502", 120.0)
dep("B240", "2026-10-09", 120.0, desc="INTERAC E-TRF FROM BOB OKAFOR")
case("REF:ETR501", "Judgement & risk", "Two Okafors gave $120; bank says 'BOB OKAFOR'", "Needs Investigation", "Ask AI -> suggests Robert; 'Start from the AI suggestion'")
for i in range(3):
    simple(250 + i, "2026-10-09", 2.0, "Riley Thompson")
case("REF:PAY250", "Judgement & risk", "Three $2 gifts from one donor in a day", "Unusual Activity", "Card testing signal on the item")

# ------------------------------------------------------------------ 6. teach once (rules learn, then fix the twin)
simple(260, "2026-10-10", 200.0, "Bodhi Achterberg", f=7.0);      case("REF:PAY260", "Teach once", "Stripe charged 3.5% (international card)", "Fee Anomaly", "Correct -> Matched, tick Teach: PAY261 fixes itself")
simple(261, "2026-10-10", 100.0, "Noa Lindgren", f=3.5);          case("REF:PAY261", "Teach once", "Same 3.5% fee - the twin", "Fee Anomaly", "Leave it: becomes Matched after you teach PAY260")
simple(262, "2026-10-04", 80.0, "Rafe Duarte", lag=5);            case("REF:PAY262", "Teach once", "Weekend payout: 5 days to the bank", "Matched - Timing Difference", "Confirm, tick Teach: PAY263 moves to one-click")
simple(263, "2026-10-05", 60.0, "Sloane Pike", lag=5);            case("REF:PAY263", "Teach once", "Same 5-day payout - the twin", "Matched - Timing Difference", "Leave it: speeds up after you teach PAY262")
for i, amt in enumerate((100.0, 150.0, 80.0)):
    ref = f"PAY27{i}"; gift(f"G27{i}", f"2026-10-1{i}", amt, ref, ["Eleanor Hughes", "Oliver Bennett", "Imogen Clarke"][i], ccy="GBP")
    net = charge(f"S27{i}", f"2026-10-1{i}", amt, ref, ccy="GBP"); dep(f"B27{i}", f"2026-10-1{i + 1}", round(net * 1.72, 2), ref)
    gl(f"J27{i}", f"2026-10-1{i}", ref, amt, fee(amt), ccy="GBP")
case("REF:PAY270", "Teach once", "UK gift in GBP, no rate file", "Manual Review - FX", "Confirm with Teach: the 1.72 rate is learned, PAY271/272 match")
case("REF:PAY271", "Teach once", "Another GBP gift at the same rate", "Manual Review - FX", "Leave it: matches after you teach PAY270")

for n in (4480, 4481):                                              # cheques the ledger books as one monthly summary
    gift(f"G{n}", "2026-10-06", 150.0 + (n - 4480) * 50, f"CHQ-{n}", {4480: "Margaret Fraser", 4481: "Peter Lindqvist"}[n], ch="Cheque"); dep(f"B{n}", "2026-10-07", 150.0 + (n - 4480) * 50, desc=f"MOBILE DEPOSIT CHQ#{n}")
case("REF:CHQ4480", "Teach once", "Cheque with no ledger line of its own (booked in a monthly summary)", "GL Posting Issue", "Confirm with Teach: CHQ4481 stops being flagged")
case("REF:CHQ4481", "Teach once", "Another cheque with no ledger line - the twin", "GL Posting Issue", "Leave it: matches after you teach CHQ4480")

# ------------------------------------------------------------------ 7. payouts and FX evidence (Payouts / PayoutItems / FXRates sheets)
for i, amt in enumerate((40.0, 60.0, 100.0)):                       # one bank line for three charges
    ref = f"PAY28{i}"; gift(f"G28{i}", "2026-10-11", amt, ref, ["Sofia Rossi", "Daniel Park", "Hannah Mensah"][i]); charge(f"S28{i}", "2026-10-11", amt, ref)
    PI.append([f"I28{i}", "PO-280", f"S28{i}", round(amt - fee(amt), 2), "CAD"])
PO.append(["PO-280", "2026-10-12", 194.0, "CAD", "CAD", 194.0, "", None, 0.0, None]); dep("B280", "2026-10-13", 194.0, desc="STRIPE PAYOUT PO-280", payout="PO-280")
G.append(["J280R", "2026-10-11", "Donation Revenue", 200.0, "CAD", "", "PO-280"]); G.append(["J280F", "2026-10-11", "Processing Fees", 6.0, "CAD", "", "PO-280"])
case("PAYOUT:PO-280", "Payouts & FX evidence", "One bank deposit for a payout of 3 gifts (ledger posts the payout)", "Matched", "Trace shows the 3 charges feeding one deposit")
for i, amt in enumerate((50.0, 70.0)):
    ref = f"PAY29{i}"; gift(f"G29{i}", "2026-10-12", amt, ref, ["Theo Martin", "Layla Haddad"][i]); charge(f"S29{i}", "2026-10-12", amt, ref)
    PI.append([f"I29{i}", "PO-290", f"S29{i}", round(amt - fee(amt), 2), "CAD"])
PI.append(["I29x", "PO-290", "S290", 48.5, "CAD"])                 # the same charge listed twice
PO.append(["PO-290", "2026-10-13", 116.4, "CAD", "CAD", 116.4, "", None, 0.0, None]); dep("B290", "2026-10-14", 116.4, desc="STRIPE PAYOUT PO-290", payout="PO-290")
G.append(["J290R", "2026-10-12", "Donation Revenue", 120.0, "CAD", "", "PO-290"]); G.append(["J290F", "2026-10-12", "Processing Fees", 3.6, "CAD", "", "PO-290"])
case("PAYOUT:PO-290", "Payouts & FX evidence", "Payout lists the same charge twice", "Payout Variance", "Check: 'Payout lists each charge once' fails")


def usd(n, rate, fxid, applied, conv_fee=1.50, approved="true"):
    ref, po = f"PAY{n}", f"PO-{n}"
    gift(f"G{n}", "2026-10-13", 500.0, ref, {300: "Jennifer Walsh", 301: "Michael Ortiz", 302: "Sarah Goldberg"}[n], ccy="USD"); net = charge(f"S{n}", "2026-10-13", 500.0, ref, ccy="USD")
    from decimal import Decimal, ROUND_HALF_UP
    amt = float((Decimal(str(net)) * Decimal(str(applied)) - Decimal(str(conv_fee))).quantize(Decimal("0.01"), ROUND_HALF_UP))
    PO.append([po, "2026-10-14", amt, "CAD", "USD", net, fxid, applied, conv_fee, "2026-10-14"]); PI.append([f"I{n}", po, f"S{n}", net, "USD"])
    dep(f"B{n}", "2026-10-14", amt, ref, payout=po); gl(f"J{n}", "2026-10-13", ref, 500.0, fee(500.0), ccy="USD", payout=po)


FX.append(["FX-1014", "USD", "CAD", 1.365, "2026-10-14", "2026-10-14", "2026-10-14", "true", "Stripe conversion notice 1014"])
FX.append(["FX-1014-DRAFT", "USD", "CAD", 1.365, "2026-10-14", "2026-10-14", "2026-10-14", "false", "Draft - not approved"])
usd(300, 1.365, "FX-1014", 1.365);                                  case("REF:PAY300", "Payouts & FX evidence", "US$500 converted at the approved rate, less a $1.50 fee", "Matched", "Check: exact to the cent, round half up")
usd(301, 1.365, "FX-1014", round(1 / 1.365, 6));                    case("REF:PAY301", "Payouts & FX evidence", "Rate applied the wrong way round", "Manual Review - FX", "'What to do': rate applied the wrong way round")
usd(302, 1.365, "FX-1014-DRAFT", 1.365);                            case("REF:PAY302", "Payouts & FX evidence", "Rate not approved (draft notice)", "Manual Review - FX", "Balancing deposit is not enough without approval")

# ------------------------------------------------------------------ 8. bad source data
gift("G310", "2026-10-14", 55.0, "PAY310", "Kit Ramos"); P.append(["S310", "Stripe", "2026-02-30", 55.0, 1.65, 53.35, "CAD", "PAY310", "Charge"])
dep("B310", "2026-10-15", 53.35, "PAY310"); gl("J310", "2026-10-14", "PAY310", 55.0, 1.65)
case("REF:PAY310", "Bad source data", "Stripe date is 30 February", "Invalid Source Data", "Never guessed: fix in the source and re-export")
gift("G311", "2026-10-14", "not-a-number", "PAY311", "Lior Shaw"); charge("S311", "2026-10-14", 70.0, "PAY311"); dep("B311", "2026-10-15", 67.9, "PAY311"); gl("J311", "2026-10-14", "PAY311", 70.0, 2.1)
case("REF:PAY311", "Bad source data", "Gift amount is text ('not-a-number')", "Invalid Source Data", "Shows the unreadable value and the row")

# ------------------------------------------------------------------ 9. donor history (for the Donors page): loyal monthly givers
for i, (donor, amt) in enumerate((("Amara Okonkwo", 25.0), ("Lucas Bergeron", 50.0), ("Priya Natarajan", 100.0))):
    for m, day in (("08", 3), ("09", 3), ("10", 3)):
        n = f"5{i}{m}"; ref = f"PAY{n}"; d = f"2026-{m}-{day:02d}"
        gift(f"G{n}", d, amt, ref, donor); net = charge(f"S{n}", d, amt, ref); dep(f"B{n}", f"2026-{m}-{day + 1:02d}", net, ref); gl(f"J{n}", d, ref, amt, fee(amt))
case("REF:PAY5010", "Donors", "Amara Okonkwo - gives $25 every month since August", "Matched", "Donors page: Trusted - every gift reconciled cleanly")
gift("G5309", "2026-09-08", 60.0, "PAY5309", "Jules Lindqvist"); n9 = charge("S5309", "2026-09-08", 60.0, "PAY5309"); dep("B5309", "2026-09-09", n9, "PAY5309"); gl("J5309", "2026-09-08", "PAY5309", 60.0, fee(60.0))
case("REF:PAY5309", "Donors", "Jules Lindqvist also gave in September (October gift was partly refunded)", "Matched", "Donors page: Needs care - check in about the refund")

gift("G5409", "2026-09-12", 40.0, "PAY5409", "Noah Fitzgerald"); n4 = charge("S5409", "2026-09-12", 40.0, "PAY5409"); dep("B5409", "2026-09-13", n4, "PAY5409"); gl("J5409", "2026-09-12", "PAY5409", 40.0, fee(40.0))
gift("G5410", "2026-10-02", 40.0, "PAY5410", "Noah Fitzgerald"); charge("S5410", "2026-10-02", 40.0, "PAY5410"); gl("J5410", "2026-10-02", "PAY5410", 40.0, fee(40.0))
case("REF:PAY5410", "Donors", "Noah Fitzgerald's October gift never reached the bank", "Missing Deposit", "Donors page: Recurring - becomes Trusted once the deposit is found")

# bank data must run to 16 Oct (sets the cut-off): a same-day cheque
gift("G399", "2026-10-16", 40.0, "CHQ-4472", "Noor Haddad", ch="Cheque"); dep("B399", "2026-10-16", 40.0, desc="MOBILE DEPOSIT CHQ#4472"); gl("J399", "2026-10-16", "CHQ-4472", 40.0)


def write(path: Path):
    wb = Workbook(); ws = wb.active; ws.title = "Donations"
    sheets = [("Donations", ["GiftID", "Date", "Donor", "Amount", "Currency", "Channel", "PaymentRef"], D),
              ("Processor", ["TxnID", "Processor", "Date", "Gross", "Fee", "Net", "Currency", "PaymentRef", "Type"], P),
              ("Bank", ["DepositID", "Date", "Amount", "Currency", "PaymentRef", "Description", "PayoutID"], B),
              ("GL", ["JournalID", "Date", "Account", "Amount", "Currency", "PaymentRef", "PayoutID"], G),
              ("Payouts", ["PayoutID", "Date", "Amount", "Currency", "SourceCurrency", "SourceNet", "FXRateID", "AppliedRate", "ConversionFee", "RateDate"], PO),
              ("PayoutItems", ["ItemID", "PayoutID", "StripeID", "Net", "Currency"], PI),
              ("FXRates", ["FXRateID", "FromCurrency", "ToCurrency", "Rate", "RateDate", "ValidFrom", "ValidTo", "Approved", "EvidenceRef"], FX)]
    for i, (name, head, rows) in enumerate(sheets):
        sh = ws if i == 0 else wb.create_sheet(name)
        sh.title = name; sh.append(head)
        for r in rows:
            sh.append(r)
    wb.save(path)


def verify(path: Path) -> dict:
    os.environ.update(RECON_WORKSPACES=tempfile.mkdtemp(), RECON_SCHEDULER="0", RECON_LOG_FILE="", RECON_LOG_LEVEL="ERROR", RECON_AI_SESSION="0")
    sys.path.insert(0, str(ROOT / "backend"))
    from app import db, importer, service
    from app.engine.statuses import STATUSES
    conn = db.connect("demo", create=True)
    importer.import_file(conn, path, "demo"); service.run(conn, "demo")
    got = {r["case_key"]: (STATUSES[r["status"]]["label"], r["route"]) for r in
           db.rows(conn, "SELECT case_key, status, route FROM recon_case WHERE run_id=?", (service.latest_run_id(conn),))}
    gap = service.overview(conn)["stats"]["bridge"]["unexplained"]
    if abs(gap) > 0.005:
        raise SystemExit(f"BANK BRIDGE DOES NOT CLOSE: {gap}")
    seg = service.donors(conn)["counts"]
    if not (seg["trusted"] >= 3 and seg["recurring"] >= 1 and seg["needs_care"] >= 1):
        raise SystemExit(f"DONOR GROUPS MISSING: {seg}")
    conn.close()
    return got


def verify_teaching(path: Path) -> list[str]:
    """Run the three 'teach once' demos as the single user would, and check each twin fixes itself."""
    from app import db, importer, service
    service.TEAM_MODE = False
    conn = db.connect("demo_teach", create=True)
    importer.import_file(conn, path, "demo"); service.run(conn, "demo")
    cid = lambda k: db.one(conn, "SELECT id FROM recon_case WHERE case_key=? AND run_id=?", (k, service.latest_run_id(conn)))["id"]
    st = lambda k: db.one(conn, "SELECT status, route FROM recon_case WHERE case_key=? AND run_id=?", (k, service.latest_run_id(conn)))
    out = []
    for key, body, twin, ok in (
            ("REF:PAY260", {"action": "correct", "final_status": "MATCHED", "reason": "International card - Stripe charges 3.5%"}, "REF:PAY261", lambda r: r["status"] == "MATCHED"),
            ("REF:PAY262", {"action": "accept", "reason": "Weekend payouts take 5 days"}, "REF:PAY263", lambda r: r["route"] == "bulk"),
            ("REF:PAY270", {"action": "accept", "reason": "Rate checked against Bank of Canada"}, "REF:PAY271", lambda r: r["status"].startswith("MATCHED")),
            ("REF:CHQ4480", {"action": "accept", "reason": "Cheques are booked in a monthly summary journal"}, "REF:CHQ4481", lambda r: r["status"].startswith("MATCHED"))):
        r = service.review(conn, cid(key), {**body, "reviewer": service.SOLO, "teach": True})
        out.append(f"{key}: learned {r['applied']} -> {twin} now {st(twin)['status']} ({st(twin)['route']})")
        if not ok(st(twin)):
            raise SystemExit("TEACH DEMO FAILED: " + out[-1])
    conn.close()
    return out


ROUTE = {"bulk": "one-click", "signoff": "sign-off", "exception": "investigate"}


def write_guide(path: Path, got: dict):
    lines = ["# WaterAid reconciliation - team demo (one workbook, every outcome)", "",
             "**File:** `WaterAid_Team_Demo.xlsx`: Donations, Processor, Bank, GL, Payouts, PayoutItems and FXRates sheets, 1-16 Oct 2026.", "",
             "## Set up (1 minute)",
             "1. Click **+ New** at the top and create an empty workspace, e.g. `team-demo`.",
             "2. **Files & runs** → drop `WaterAid_Team_Demo.xlsx`. It reconciles straight away.",
             "3. Open **Review queue**. Type the reference (e.g. `PAY220`) in the search box to jump to any case below.", "",
             "## A 15-minute demo",
             "1. **Today** - the four piles, readiness, and *every bank dollar accounted for*.",
             "2. **Everyday:** open `PAY201` (one-click), then `CHQ4471` (cheque matched from the bank description).",
             "3. **Something wrong:** `PAY220` (ledger $25 instead of $250 - *What to do* names the fix), then `PAY210` (missing deposit - dashed red box).",
             "4. **Judgement:** `ETR501` → **Ask AI** → it picks Robert Okafor; *Start from the AI suggestion*.",
             "5. **Teach once:** open `PAY260` → **Correct it** → Matched, tick **Teach**, save. `PAY261` turns Matched by itself. Then `PAY270` → **Confirm**, tick **Teach**: the GBP rate is learned and `PAY271/272` match. Same for `CHQ4480` (no ledger line per cheque) → `CHQ4481`. (Teaching on `PAY302` learns nothing on purpose - its rate is unapproved in the FX file, and the message says so.)",
             "6. **Payouts & FX evidence:** `PO-280` (3 gifts, one deposit), `PAY300` (exact conversion), `PAY301` (rate applied the wrong way round).",
             "7. **Risk & fraud** - each pattern says what it looks like and what to do; card testing (`PAY250`) can never be approved in one click.",
             "8. **Donors** - Amara, Lucas and Priya are *Trusted* (monthly since August, every gift clean); download the list to thank them.",
             "9. **Rules & learning** - the rules you just taught, with **Undo**. Finish on **Presentation**.", "",
             "## Every case", ""]
    group = None
    for c in CASES:
        if c["group"] != group:
            group = c["group"]
            lines += ["", f"### {group}", "", "| Look for | What it is | Outcome | Pile | Show / do |", "|---|---|---|---|---|"]
        key = c["key"].replace("REF:", "").replace("PAYOUT:", "").replace("ORPHAN:bank:", "").split("#")[0]
        lines.append(f"| `{key}` | {c['what']} | **{c['expect']}** | {ROUTE.get(got[c['key']][1], got[c['key']][1])} | {c['show']} |")
    lines += ["", "*This guide is generated together with the workbook, and every case above was checked against the engine (`scripts/make_team_demo.py`).*", ""]
    path.write_text("\n".join(lines))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    xlsx = OUT / "WaterAid_Team_Demo.xlsx"
    write(xlsx)
    got = verify(xlsx)
    bad = [(c["key"], c["expect"], got.get(c["key"])) for c in CASES if (got.get(c["key"]) or ("-",))[0] != c["expect"]]
    for b in bad:
        print("MISMATCH", b)
    if bad:
        sys.exit(1)
    json.dump([{**c, "route": got[c["key"]][1]} for c in CASES], open(OUT / "expected.json", "w"), indent=1)
    for line in verify_teaching(xlsx):
        print("  teach:", line)
    write_guide(OUT / "DEMO_GUIDE.md", got)
    print(f"{len(CASES)} demo cases, all land where expected -> {xlsx}")
