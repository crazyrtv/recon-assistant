"""Smallest dataset that shows the whole learning loop: teach once -> proposal -> back-test -> approve -> the twin item fixes itself."""
import csv, sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data" / "learn_rules"
G, P, B, L = [], [], [], []

def item(n, day, amount, donor, fee_pct=0.03, lag=1):
    ref, f = f"PAY{n}", round(amount * fee_pct, 2)
    d, dep = f"2026-10-{day:02d}", f"2026-10-{day + lag:02d}"
    G.append({"GiftID": f"G{n}", "Date": d, "Donor": donor, "Amount": amount, "Currency": "CAD", "Channel": "Fundraise Up", "PaymentRef": ref})
    P.append({"TxnID": f"S{n}", "Processor": "Stripe", "Date": d, "Gross": amount, "Fee": f, "Net": round(amount - f, 2), "Currency": "CAD", "PaymentRef": ref, "Type": "Charge", "PayoutID": ""})
    B.append({"DepositID": f"B{n}", "Date": dep, "Amount": round(amount - f, 2), "Currency": "CAD", "PaymentRef": ref, "Description": "STRIPE PAYMENT"})
    L.append({"JournalID": f"J{n}R", "Date": d, "Account": "Donation Revenue", "Amount": amount, "Currency": "CAD", "PaymentRef": ref})
    L.append({"JournalID": f"J{n}F", "Date": d, "Account": "Processing Fees", "Amount": f, "Currency": "CAD", "PaymentRef": ref})

item(201, 1, 100.0, "Avery Tremblay")                       # normal: for comparison
item(202, 2, 200.0, "Harper Nakamura", fee_pct=0.035)       # international card fee - you teach this one
item(203, 3, 100.0, "Kai Moreau", fee_pct=0.035)            # same pattern - fixes itself after approval
item(204, 4, 80.0, "Elliot Dubois", lag=5)                  # weekend payout: 5 days - you teach this one
item(205, 5, 60.0, "Jules Lindqvist", lag=5)                # same pattern - fixes itself after approval

OUT.mkdir(parents=True, exist_ok=True)
for name, rows in (("1_donations_FundraiseUp.csv", G), ("2_processor_Stripe.csv", P), ("3_bank_statement.csv", B), ("4_general_ledger.csv", L)):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("wrote", OUT)
