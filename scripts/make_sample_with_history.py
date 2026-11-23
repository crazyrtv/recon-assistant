"""The challenge's A1 sample plus two earlier gifts from one donor, so the Donors page has a trusted donor.

    .venv/bin/python scripts/make_sample_with_history.py
Reads data/sample/A1 Sample Data (original).xlsx (unchanged) and writes data/sample/A1 Sample Data.xlsx, which the app's
'sample' workspace uses. Donor 001 also gave $200 on 8 July and 8 August: charged, banked next day and booked - all clean.
Also adds card testing (Donor 099) and a double charge (Donor 044) for the Risk & fraud page.
"""
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parents[1] / "data" / "sample"
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.names import donor_name  # noqa: E402

wb = openpyxl.load_workbook(ROOT / "A1 Sample Data (original).xlsx")
real = lambda label: donor_name((int(label.split()[-1]) * 37 + 11) % 3600) if isinstance(label, str) and label.startswith("Donor ") else label
for row in wb["Donations"].iter_rows(min_row=2):   # 'Donor 001' -> an invented, realistic name (same donor -> same name)
    row[2].value = real(row[2].value)
for n, d, dep in ((1101, "2026-07-08", "2026-07-09"), (1102, "2026-08-08", "2026-08-09")):
    ref = f"PAY{9000 + n}"
    wb["Donations"].append([f"D{n}", d, real("Donor 001"), 200, "CAD", "Fundraise Up", ref])
    wb["Stripe"].append([f"S{5000 + n}", d, 200, 6, 194, "CAD", ref, "Charge"])
    wb["Bank"].append([f"B{7000 + n}", dep, 194, "CAD", ref])
    wb["GL"].append([f"J{n}R", d, "Donation Revenue", 200, "CAD", ref])
    wb["GL"].append([f"J{n}F", d, "Processing Fees", 6, "CAD", ref])
    ak = wb["AnswerKey"]
    last = max(r for r in range(2, ak.max_row + 1) if ak.cell(r, 1).value and str(ak.cell(r, 1).value).startswith("D"))
    ak.insert_rows(last + 1)  # answers sit above the legend block, which follows a blank row
    for col, v in enumerate([f"D{n}", "Matched", "Perfect Match", f"S{5000 + n}", f"B{7000 + n}", "Earlier gift from Donor 001 (donor history)"], start=1):
        ak.cell(last + 1, col, v)
# Fraud patterns, so the Risk & fraud page has something to show:
#  - card testing: three $2 gifts from one donor on one day (all charged and banked);
#  - possible double charge: one donor charged $250 twice on the same day under two payment references.
def gift_row(n, d, donor, amt, scenario, status, note):
    ref = f"PAY{9000 + n}"
    f = round(amt * 0.03, 2); net = round(amt - f, 2)
    wb["Donations"].append([f"D{n}", d, donor, amt, "CAD", "Fundraise Up", ref])
    wb["Stripe"].append([f"S{5000 + n}", d, amt, f, net, "CAD", ref, "Charge"])
    wb["Bank"].append([f"B{7000 + n}", d[:-2] + f"{int(d[-2:]) + 1:02d}", net, "CAD", ref])
    wb["GL"].append([f"J{n}R", d, "Donation Revenue", amt, "CAD", ref])
    wb["GL"].append([f"J{n}F", d, "Processing Fees", f, "CAD", ref])
    ak = wb["AnswerKey"]
    last = max(r for r in range(2, ak.max_row + 1) if ak.cell(r, 1).value and str(ak.cell(r, 1).value).startswith("D"))
    ak.insert_rows(last + 1)
    for col, v in enumerate([f"D{n}", status, scenario, f"S{5000 + n}", f"B{7000 + n}", note], start=1):
        ak.cell(last + 1, col, v)


for k in range(3):
    gift_row(1110 + k, "2026-09-18", real("Donor 099"), 2, "Card testing", "Unusual Activity", "Three tiny gifts from one donor in a day - possible stolen-card test")
gift_row(1120, "2026-09-21", real("Donor 044"), 250, "Perfect Match", "Matched", "First of two identical charges")
gift_row(1121, "2026-09-21", real("Donor 044"), 250, "Double charge", "Possible Double Charge", "Same donor, amount and day under a second reference")

wb.save(ROOT / "A1 Sample Data.xlsx")
print("wrote", ROOT / "A1 Sample Data.xlsx")
