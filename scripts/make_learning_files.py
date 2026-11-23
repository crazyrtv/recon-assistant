"""4 small files - one example of each situation - to learn the tool end to end."""
import csv, sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data" / "learn"
G, P, B, L = [], [], [], []
fee = lambda a, pct=0.03: round(a * pct, 2)

def gift(gid, d, amt, ref, donor, ch="Fundraise Up", ccy="CAD"):
    G.append({"GiftID": gid, "Date": d, "Donor": donor, "Amount": amt, "Currency": ccy, "Channel": ch, "PaymentRef": ref})
def charge(tid, d, gross, ref, f=None, ccy="CAD", typ="Charge"):
    f = fee(gross) if f is None else f
    P.append({"TxnID": tid, "Processor": "Stripe", "Date": d, "Gross": gross, "Fee": f, "Net": round(gross - f, 2), "Currency": ccy, "PaymentRef": ref, "Type": typ, "PayoutID": ""})
def dep(bid, d, amt, ref="", desc="STRIPE PAYMENT"):
    B.append({"DepositID": bid, "Date": d, "Amount": round(amt, 2), "Currency": "CAD", "PaymentRef": ref, "Description": desc})
def gl(j, d, ref, rev, f=0.0, refund=0.0):
    L.append({"JournalID": j + "R", "Date": d, "Account": "Donation Revenue", "Amount": rev, "Currency": "CAD", "PaymentRef": ref})
    if f: L.append({"JournalID": j + "F", "Date": d, "Account": "Processing Fees", "Amount": f, "Currency": "CAD", "PaymentRef": ref})
    if refund: L.append({"JournalID": j + "X", "Date": d, "Account": "Donation Refunds", "Amount": -refund, "Currency": "CAD", "PaymentRef": ref})

# 1 clean, small -> one click
gift("G101", "2026-10-05", 50.0, "PAY101", "Avery Tremblay"); charge("S101", "2026-10-05", 50.0, "PAY101"); dep("B101", "2026-10-06", 48.5, "PAY101"); gl("J101", "2026-10-05", "PAY101", 50.0, 1.5)
# 2 clean, large -> sign-off
gift("G102", "2026-10-06", 750.0, "PAY102", "Harper Nakamura"); charge("S102", "2026-10-06", 750.0, "PAY102"); dep("B102", "2026-10-07", 727.5, "PAY102"); gl("J102", "2026-10-06", "PAY102", 750.0, 22.5)
# 3 deposit 3 days later -> timing difference
gift("G103", "2026-10-07", 100.0, "PAY103", "Kai Moreau"); charge("S103", "2026-10-07", 100.0, "PAY103"); dep("B103", "2026-10-10", 97.0, "PAY103"); gl("J103", "2026-10-07", "PAY103", 100.0, 3.0)
# 4 money never reached the bank -> missing deposit
gift("G104", "2026-10-05", 80.0, "PAY104", "Elliot Dubois"); charge("S104", "2026-10-05", 80.0, "PAY104"); gl("J104", "2026-10-05", "PAY104", 80.0, 2.4)
# 5 money arrived, nobody entered the gift -> missing donation
charge("S105", "2026-10-08", 60.0, "PAY105"); dep("B105", "2026-10-09", 58.2, "PAY105"); gl("J105", "2026-10-08", "PAY105", 60.0, 1.8)
# 6 partial refund -> refund
gift("G106", "2026-10-08", 120.0, "PAY106", "Jules Lindqvist"); charge("S106", "2026-10-08", 120.0, "PAY106"); charge("R106", "2026-10-09", -20.0, "PAY106", f=0.0, typ="Refund")
dep("B106", "2026-10-10", 96.4, "PAY106"); gl("J106", "2026-10-08", "PAY106", 120.0, 3.6, refund=20.0)
# 7 same Stripe row twice -> duplicate
gift("G107", "2026-10-09", 40.0, "PAY107", "Morgan Bellamy"); charge("S107", "2026-10-09", 40.0, "PAY107"); P.append(dict(P[-1])); dep("B107", "2026-10-10", 38.8, "PAY107"); gl("J107", "2026-10-09", "PAY107", 40.0, 1.2)
# 8 US dollars -> FX review
gift("G108", "2026-10-09", 100.0, "PAY108", "Quinn Rasmussen", ccy="USD"); charge("S108", "2026-10-09", 100.0, "PAY108", ccy="USD"); dep("B108", "2026-10-10", 132.89, "PAY108"); gl("J108", "2026-10-09", "PAY108", 137.0, 4.11)
# 9 Stripe charged 3.5% -> fee anomaly
gift("G109", "2026-10-10", 200.0, "PAY109", "Bodhi Achterberg"); charge("S109", "2026-10-10", 200.0, "PAY109", f=7.0); dep("B109", "2026-10-11", 193.0, "PAY109"); gl("J109", "2026-10-10", "PAY109", 200.0, 7.0)
# 10 gift keyed $125, charged $152 -> amount mismatch
gift("G110", "2026-10-10", 125.0, "PAY110", "Sasha Castellano"); charge("S110", "2026-10-10", 152.0, "PAY110"); dep("B110", "2026-10-11", 147.44, "PAY110"); gl("J110", "2026-10-10", "PAY110", 152.0, 4.56)
# 11 ledger posted $25 instead of $250 -> GL posting issue
gift("G111", "2026-10-11", 250.0, "PAY111", "Wren Esposito"); charge("S111", "2026-10-11", 250.0, "PAY111"); dep("B111", "2026-10-12", 242.5, "PAY111"); gl("J111", "2026-10-11", "PAY111", 25.0, 7.5)
# 12 cheque, number in the bank description -> matched
gift("G112", "2026-10-12", 300.0, "CHQ-4471", "Blake Fontaine", ch="Cheque"); dep("B112", "2026-10-13", 300.0, desc="MOBILE DEPOSIT CHQ#4471"); gl("J112", "2026-10-12", "CHQ-4471", 300.0)
# 13 two Okafors gave $120 by e-transfer; bank says "BOB OKAFOR" -> needs investigation, AI suggests
gift("G113", "2026-10-12", 120.0, "ETR-501", "Robert Okafor", ch="E-transfer"); gl("J113", "2026-10-12", "ETR-501", 120.0)
gift("G114", "2026-10-12", 120.0, "ETR-502", "Rosa Okafor", ch="E-transfer"); gl("J114", "2026-10-12", "ETR-502", 120.0)
dep("B113", "2026-10-13", 120.0, desc="INTERAC E-TRF FROM BOB OKAFOR")
# 14 bank interest -> unidentified deposit
dep("B114", "2026-10-14", 12.34, desc="INTEREST PAID")
# 15 three $2 gifts from one donor in a day -> card testing (risk)
for i in range(3):
    r = f"PAY12{i}"; gift(f"G12{i}", "2026-10-13", 2.0, r, "Riley Thompson"); charge(f"S12{i}", "2026-10-13", 2.0, r); dep(f"B12{i}", "2026-10-14", 1.94, r); gl(f"J12{i}", "2026-10-13", r, 2.0, 0.06)
# 16 given on the last day of bank data -> not yet due
gift("G116", "2026-10-16", 75.0, "PAY116", "Tatum Gallagher"); charge("S116", "2026-10-16", 75.0, "PAY116"); gl("J116", "2026-10-16", "PAY116", 75.0, 2.25)
# bank data must run to 16 Oct: a same-day cheque
gift("G117", "2026-10-16", 40.0, "CHQ-4472", "Noor Haddad", ch="Cheque"); dep("B117", "2026-10-16", 40.0, desc="MOBILE DEPOSIT CHQ#4472"); gl("J117", "2026-10-16", "CHQ-4472", 40.0)

OUT.mkdir(parents=True, exist_ok=True)
for name, rows in (("1_donations_FundraiseUp.csv", G), ("2_processor_Stripe.csv", P), ("3_bank_statement.csv", B), ("4_general_ledger.csv", L)):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(G), "gifts,", len(P), "processor rows,", len(B), "bank lines,", len(L), "ledger lines ->", OUT)
