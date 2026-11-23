"""Create 16 demo files: 4 days x (donations, processor, bank, ledger), each day's own activity.

Every special case is a small 'story' that plays out over the days, e.g. a deposit that arrives
three days late, a gift whose amount is corrected the next day, or an e-transfer that only
becomes clear when the second payment arrives. Run them one day at a time and watch.
"""
import csv, json, shutil, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.names import donor_name  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data" / "demo_days"
DAYS = ["2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16"]
LABEL = {d: f"Day{i + 1}_{d}" for i, d in enumerate(DAYS)}
FEE = 0.03
gifts, proc, bank, gl = (defaultdict(list) for _ in range(4))
stories = []
n = {"g": 2000, "s": 8000, "b": 9000, "j": 5000, "ref": 7000}


def nid(k, pre):
    n[k] += 1
    return f"{pre}{n[k]}"


def gift(day, amount, ref, donor, channel="Fundraise Up", ccy="CAD", date=None, gid=None):
    gid = gid or nid("g", "G")
    gifts[day].append({"GiftID": gid, "Date": date or day, "Donor": donor, "Amount": amount, "Currency": ccy, "Channel": channel, "PaymentRef": ref})
    return gid


def charge(day, gross, ref, date=None, fee=None, ccy="CAD", tid=None, typ="Charge"):
    fee = round(gross * FEE, 2) if fee is None else fee
    tid = tid or nid("s", "S")
    proc[day].append({"TxnID": tid, "Processor": "Stripe", "Date": date or day, "Gross": gross, "Fee": fee, "Net": round(gross - fee, 2),
                      "Currency": ccy, "PaymentRef": ref, "Type": typ, "PayoutID": ""})
    return tid


def deposit(day, amount, ref="", desc="STRIPE PAYMENT", ccy="CAD"):
    bid = nid("b", "B")
    bank[day].append({"DepositID": bid, "Date": day, "Amount": round(amount, 2), "Currency": ccy, "PaymentRef": ref, "Description": desc})
    return bid


def post(day, ref, revenue, fee=0.0, date=None, refund=0.0, jid=None, ccy="CAD"):
    j = jid or nid("j", "J")
    rows = [{"JournalID": f"{j}R", "Date": date or day, "Account": "Donation Revenue", "Amount": round(revenue, 2), "Currency": ccy, "PaymentRef": ref}]
    if fee:
        rows.append({"JournalID": f"{j}F", "Date": date or day, "Account": "Processing Fees", "Amount": round(fee, 2), "Currency": ccy, "PaymentRef": ref})
    if refund:
        rows.append({"JournalID": f"{j}X", "Date": date or day, "Account": "Donation Refunds", "Amount": -round(refund, 2), "Currency": ccy, "PaymentRef": ref})
    gl[day].extend(rows)
    return j


def story(key, title, plan):
    stories.append({"key": key, "title": title, "plan": plan})


def nxt(day):
    i = DAYS.index(day)
    return DAYS[i + 1] if i + 1 < len(DAYS) else None


donors = iter(donor_name(i) for i in range(10001, 10999))
import itertools
amounts = itertools.cycle([25, 50, 100, 35, 75, 20, 150, 60, 40, 250, 30, 45, 120, 80, 55, 90, 65, 110, 70, 125, 200, 85, 95, 15, 300, 105, 130, 140])

# ---- ordinary gifts: charged the same day, money in the bank the next day -----------------
for day, count in zip(DAYS, (8, 8, 8, 6)):
    for _ in range(count):
        a = float(next(amounts))
        ref = nid("ref", "PAY")
        gift(day, a, ref, next(donors))
        charge(day, a, ref)
        post(day, ref, a, round(a * FEE, 2))
        if nxt(day):
            deposit(nxt(day), a - round(a * FEE, 2), ref)
story("ordinary", "Ordinary online gifts (30)", {d: "Not yet due on the day they are given; Matched the next day when the bank file shows the money." for d in DAYS[:1]})

D1, D2, D3, D4 = DAYS
# S1 cheque, deposited the same day
gift(D1, 250.0, "CHQ-4471", "Avery Tremblay", channel="Cheque"); deposit(D1, 250.0, desc="MOBILE DEPOSIT CHQ#4471"); post(D1, "CHQ-4471", 250.0)
story("REF:CHQ4471", "Cheque deposited the same day", {D1: "Matched (cheque number read from the bank description)"})
# S2 e-transfer matched on name
gift(D1, 75.0, "ETR-501", "Harper Nakamura", channel="E-transfer"); deposit(D1, 75.0, desc="INTERAC E-TRF FROM H NAKAMURA"); post(D1, "ETR-501", 75.0)
story("REF:ETR501", "E-transfer matched on amount + donor name", {D1: "Matched (name + amount)"})
# S3 charge with no gift until day 2
ref = nid("ref", "PAY"); charge(D1, 100.0, ref); post(D1, ref, 100.0, 3.0); deposit(D2, 97.0, ref)
gift(D2, 100.0, ref, "Noor Haddad", date=D1)
story(f"REF:{ref}", "Money arrived but the gift was entered a day late", {D1: "Missing Donation", D2: "Matched - resolved (gift record added)"})
# S4 gift whose Stripe charge only appears in day 2's export
ref = nid("ref", "PAY"); gift(D1, 60.0, ref, "Kai Moreau"); post(D1, ref, 60.0, 1.8)
charge(D2, 60.0, ref, date=D1); deposit(D2, 58.2, ref)
story(f"REF:{ref}", "Payment missing from the first Stripe export", {D1: "Missing Processor Record", D2: "Matched - resolved"})
# S5 deposit three days late
ref = nid("ref", "PAY"); gift(D1, 150.0, ref, "Elliot Dubois"); charge(D1, 150.0, ref); post(D1, ref, 150.0, 4.5); deposit(D4, 145.5, ref)
story(f"REF:{ref}", "Bank deposit arrives 3 days later", {D1: "Not yet due", D2: "Not yet due", D3: "Not yet due", D4: "Matched - Timing Difference"})
# S6 deposit never arrives
ref = nid("ref", "PAY"); gift(D1, 200.0, ref, "Jules Lindqvist"); charge(D1, 200.0, ref); post(D1, ref, 200.0, 6.0)
story(f"REF:{ref}", "Bank deposit never arrives", {D1: "Not yet due", D2: "Not yet due", D3: "Not yet due", D4: "Missing Deposit (now overdue)"})
# S7 gift keyed wrongly, corrected next day
ref = nid("ref", "PAY"); g7 = gift(D2, 125.0, ref, "Morgan Bellamy"); charge(D2, 152.0, ref); post(D2, ref, 152.0, 4.56); deposit(D3, 147.44, ref)
gift(D3, 152.0, ref, "Morgan Bellamy", date=D2, gid=g7)
story(f"REF:{ref}", "Gift amount keyed wrongly ($125 vs $152), corrected next day", {D2: "Amount Mismatch", D3: "Matched - resolved (corrected row replaces the old one)"})
# S8 card testing
for _ in range(4):
    ref = nid("ref", "PAY"); gift(D2, 2.0, ref, "Donor 66666"); charge(D2, 2.0, ref); post(D2, ref, 2.0, 0.06); deposit(D3, 1.94, ref)
story("card-testing", "4 tiny gifts from one donor in a day (card testing)", {D2: "Flagged as a risk (exception)", D3: "Unusual Activity"})
# S9 large gift
ref = nid("ref", "PAY"); gift(D2, 5000.0, ref, "Blue River Family Foundation"); charge(D2, 5000.0, ref); post(D2, ref, 5000.0, 150.0); deposit(D3, 4850.0, ref)
story(f"REF:{ref}", "Large gift ($5,000) needs individual sign-off", {D2: "Not yet due", D3: "Matched - sign-off required"})
# S10 nickname puzzle that clears itself
gift(D2, 120.0, "ETR-502", "Robert Okafor", channel="E-transfer"); post(D2, "ETR-502", 120.0)
gift(D2, 120.0, "ETR-503", "Rosa Okafor", channel="E-transfer"); post(D2, "ETR-503", 120.0)
deposit(D2, 120.0, desc="INTERAC E-TRF FROM BOB OKAFOR"); deposit(D3, 120.0, desc="INTERAC E-TRF FROM ROSA OKAFOR")
story("REF:ETR502", "Two Okafors gave $120; the bank says 'BOB OKAFOR'", {D2: "Needs Investigation (AI suggests Robert)", D3: "Matched - resolved once Rosa's own transfer arrives"})
# S11 partial refund, ledger reversal posted a day late
ref = nid("ref", "PAY"); gift(D1, 100.0, ref, "Sasha Castellano"); charge(D1, 100.0, ref); j11 = post(D1, ref, 100.0, 3.0); deposit(D2, 97.0, ref)
charge(D3, -40.0, ref, fee=0.0, tid="R8101", typ="Refund"); deposit(D3, -40.0, ref, desc="STRIPE REFUND")
gl[D4].append({"JournalID": "J9911X", "Date": D3, "Account": "Donation Refunds", "Amount": -40.0, "Currency": "CAD", "PaymentRef": ref})
story(f"REF:{ref}", "Donor gets $40 back two days later", {D2: "Matched", D3: "Manual Review - Refund (ledger reversal missing)", D4: "Manual Review - Refund (ledger now posted - just confirm)"})
# S12 repeated row inside one export
ref = nid("ref", "PAY"); gift(D3, 65.0, ref, "Wren Esposito"); t12 = charge(D3, 65.0, ref); proc[D3].append(dict(proc[D3][-1])); post(D3, ref, 65.0, 1.95); deposit(D4, 63.05, ref)
story(f"REF:{ref}", "Same Stripe row twice in one export", {D3: "Potential Duplicate (counted once)"})
# S13 US-dollar gift
ref = nid("ref", "PAY"); gift(D3, 100.0, ref, "Quinn Rasmussen", ccy="USD"); charge(D3, 100.0, ref, ccy="USD"); post(D3, ref, 137.0, 4.11); deposit(D4, 132.89, ref)
story(f"REF:{ref}", "Gift in US dollars", {D3: "Not yet due", D4: "Manual Review - FX (no documented rate loaded)"})
# S14 chargeback
ref = nid("ref", "PAY"); gift(D2, 250.0, ref, "Tatum Gallagher"); charge(D2, 250.0, ref); post(D2, ref, 250.0, 7.5); deposit(D3, 242.5, ref)
charge(D4, -250.0, ref, fee=15.0, tid="DP8201", typ="Dispute"); deposit(D4, -265.0, ref, desc="STRIPE DISPUTE DEBIT")
gl[D4] += [{"JournalID": "J9914X", "Date": D4, "Account": "Donation Refunds", "Amount": -250.0, "Currency": "CAD", "PaymentRef": ref},
           {"JournalID": "J9914F", "Date": D4, "Account": "Processing Fees", "Amount": 15.0, "Currency": "CAD", "PaymentRef": ref}]
story(f"REF:{ref}", "Donor's bank disputes the payment", {D3: "Matched", D4: "Manual Review - Chargeback"})
# S15 interest
deposit(D4, 12.34, desc="INTEREST PAID")
story("interest", "Bank interest (not a donation)", {D4: "Unidentified Deposit"})
# S16 re-sent lines (overlap): day 3's bank file repeats the last two lines of day 2's
bank[D3] = bank[D2][-2:] + bank[D3]
story("overlap", "Day 3 bank file repeats two lines from day 2", {D3: "Ignored as 'already imported' - nothing counted twice"})
# S17 3.5% fee
ref = nid("ref", "PAY"); gift(D2, 200.0, ref, "Bodhi Achterberg"); charge(D2, 200.0, ref, fee=7.0); post(D2, ref, 200.0, 7.0); deposit(D3, 193.0, ref)
story(f"REF:{ref}", "International card: Stripe charged 3.5%", {D2: "Not yet due (fee warning)", D3: "Fee Anomaly"})
# S18 cheque with a ledger typo, corrected next day
gift(D1, 500.0, "CHQ-4472", "Blake Fontaine", channel="Cheque"); deposit(D1, 500.0, desc="MOBILE DEPOSIT CHQ#4472")
post(D1, "CHQ-4472", 50.0, jid="J9918")
gl[D2].append({"JournalID": "J9918R", "Date": D1, "Account": "Donation Revenue", "Amount": 500.0, "Currency": "CAD", "PaymentRef": "CHQ-4472"})
story("REF:CHQ4472", "Ledger posted $50 instead of $500, fixed next day", {D1: "GL Posting Issue", D2: "Matched - resolved (corrected journal replaces the old one)"})

# ---- write ---------------------------------------------------------------------------------
if OUT.exists():
    shutil.rmtree(OUT)
files = []
for d in DAYS:
    folder = OUT / LABEL[d]
    folder.mkdir(parents=True)
    for name, rows in (("1_donations_FundraiseUp", gifts[d]), ("2_processor_Stripe", proc[d]), ("3_bank_statement", bank[d]), ("4_general_ledger", gl[d])):
        p = folder / f"{name}_{d}.csv"
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        files.append(p)
(OUT / "stories.json").write_text(json.dumps(stories, indent=1))
print(len(files), "files in", OUT)
