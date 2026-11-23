"""Synthetic month of donation data with an answer key.

Assumptions (stated, as the brief asks):
  * Volume: n gifts in one month (default 3,000; campaign spikes tested up to 25,000).
  * Currencies: routine gifts are CAD; foreign-currency gifts (USD, GBP, EUR, and AUD to test
    "no documented rate") appear as deliberate FX edge cases (~9 per 3,000 gifts).
  * Channels: Fundraise Up/Stripe ~70% (half paid out per transaction with a reference,
    half in daily batched payouts), CanadaHelps ~12% (twice-monthly disbursement),
    PAD ~10% (monthly draw), cheques ~4%, e-transfers ~4%.
  * Statement period is the calendar month; bank lines after month end are not in the export.
No real donor, card or account data: every donor name is invented (app/names.py).
"""
from __future__ import annotations

import csv
import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import openpyxl

from .names import donor_name

FIRST = ["Avery", "Blake", "Casey", "Devon", "Elliot", "Finley", "Harper", "Indra", "Jules", "Kai", "Logan", "Morgan", "Noor",
         "Oakley", "Parker", "Quinn", "Reese", "Sasha", "Tatum", "Uma", "Vesna", "Wren", "Yael", "Zion", "Amani", "Bodhi",
         "Cleo", "Dara", "Emeka", "Farah", "Gael", "Hana", "Ilan", "Jaya", "Kenji", "Leila", "Mateo", "Nia", "Omar", "Priya"]
LAST = ["Abara", "Bergstrom", "Castellano", "Dubois", "Eriksen", "Fontaine", "Gallagher", "Haddad", "Ibarra", "Jovanovic",
        "Kowalczyk", "Lindqvist", "Moreau", "Nakamura", "Okonkwo", "Pellerin", "Quintero", "Rasmussen", "Sorensen", "Tremblay",
        "Umarov", "Vasquez", "Whitfield", "Xiong", "Yamamoto", "Zielinski", "Achterberg", "Bellamy", "Chaudhry", "Delacroix",
        "Esposito", "Fairweather", "Gunawardena", "Holloway", "Iwasaki", "Jablonski", "Kaplan", "Lafleur", "Mbeki", "Novak",
        "Ostrowski", "Papadopoulos", "Quayle", "Rahman", "Santangelo", "Thibodeau", "Underwood", "Valdivia", "Wojcik", "Yilmaz"]
AMOUNTS = [10, 15, 20, 25, 30, 35, 40, 50, 60, 75, 100, 120, 150, 200, 250, 300, 500, 750, 1000]
AMOUNT_W = [5, 4, 10, 14, 7, 3, 4, 14, 4, 6, 10, 2, 4, 5, 3, 1.5, 2, 0.6, 0.6]
NICK_PAIRS = [("BILL", "William", "Wilma"), ("BOB", "Robert", "Rosa"), ("PEGGY", "Margaret", "Marisol"), ("DICK", "Richard", "Rita")]


@dataclass
class World:
    year: int
    month: int
    rng: random.Random
    donations: list = field(default_factory=list)
    processor: list = field(default_factory=list)
    bank: list = field(default_factory=list)
    gl: list = field(default_factory=list)
    key: list = field(default_factory=list)
    fx: dict = field(default_factory=dict)
    seq: dict = field(default_factory=lambda: defaultdict(int))
    used_nets: set = field(default_factory=set)
    batched: list = field(default_factory=list)       # (charge row, date) for daily Stripe payouts
    period_end: date = None

    def next(self, k: str, start: int) -> int:
        self.seq[k] += 1
        return start + self.seq[k]

    def day(self, lo=1, hi=None) -> date:
        hi = hi or self.period_end.day
        return date(self.year, self.month, self.rng.randint(lo, hi))

    def amount(self) -> float:
        return float(self.rng.choices(AMOUNTS, AMOUNT_W)[0])

    def unique_amount(self, base: float | None = None) -> float:
        # Odd amounts that cannot collide with another unreferenced item.
        while True:
            a = round((base or self.rng.choice([45, 65, 85, 95, 110, 135, 165, 185, 215, 260, 340])) + self.rng.randint(1, 99) / 100, 2)
            net = round(a - round(a * 0.03, 2), 2)
            if net not in self.used_nets:
                self.used_nets.add(net)
                return a


def _fee(gross, pct=0.03, fixed=0.0):
    return round(gross * pct + fixed, 2)


class Gen:
    def __init__(self, w: World):
        self.w = w

    # ---- primitives
    def gift(self, d, amount, ccy="CAD", channel="Fundraise Up", ref=None, donor=None, gid=None):
        w = self.w
        gid = gid or f"G{w.next('gift', 100000)}"
        donor = donor or donor_name(w.next('donor', 10000))
        w.donations.append({"GiftID": gid, "Date": d.isoformat(), "Donor": donor, "Amount": amount, "Currency": ccy,
                            "Channel": channel, "PaymentRef": ref or ""})
        return gid

    def ref(self):
        return f"PAY{self.w.next('ref', 500000)}"

    def charge(self, d, gross, ccy="CAD", ref="", processor="Stripe", pct=0.03, fixed=0.0, payout="", tid=None, fee=None):
        w = self.w
        pre = {"Stripe": "S", "CanadaHelps": "CH-", "PAD": "PAD-"}[processor]
        tid = tid or f"{pre}{w.next('proc' + processor, 700000)}"
        fee = _fee(gross, pct, fixed) if fee is None else fee
        row = {"TxnID": tid, "Processor": processor, "Date": d.isoformat(), "Gross": gross, "Fee": fee, "Net": round(gross - fee, 2),
               "Currency": ccy, "PaymentRef": ref, "Type": "Charge", "PayoutID": payout}
        w.processor.append(row)
        return row

    def refund(self, d, amount, ccy, ref, processor="Stripe", payout=""):
        tid = f"R{self.w.next('refund', 800000)}"
        self.w.processor.append({"TxnID": tid, "Processor": processor, "Date": d.isoformat(), "Gross": -amount, "Fee": 0, "Net": -amount,
                                 "Currency": ccy, "PaymentRef": ref, "Type": "Refund", "PayoutID": payout})
        return tid

    def deposit(self, d, amount, ccy="CAD", ref="", desc=""):
        if d > self.w.period_end:
            return None
        did = f"B{self.w.next('bank', 900000)}"
        self.w.bank.append({"DepositID": did, "Date": d.isoformat(), "Amount": round(amount, 2), "Currency": ccy,
                            "PaymentRef": ref, "Description": desc})
        return did

    def post_gl(self, d, ref, revenue, fee=0.0, refund=0.0, ccy="CAD", extra_fee=0.0, skip=()):
        n = self.w.next("gl", 100000)
        ids = []
        if "R" not in skip:
            self.w.gl.append({"JournalID": f"J{n}R", "Date": d.isoformat(), "Account": "Donation Revenue", "Amount": round(revenue, 2),
                              "Currency": ccy, "PaymentRef": ref})
            ids.append(f"J{n}R")
        if (fee or extra_fee) and "F" not in skip:
            self.w.gl.append({"JournalID": f"J{n}F", "Date": d.isoformat(), "Account": "Processing Fees", "Amount": round(fee + extra_fee, 2),
                              "Currency": ccy, "PaymentRef": ref})
            ids.append(f"J{n}F")
        if refund and "X" not in skip:
            self.w.gl.append({"JournalID": f"J{n}X", "Date": d.isoformat(), "Account": "Donation Refunds", "Amount": -round(refund, 2),
                              "Currency": ccy, "PaymentRef": ref})
            ids.append(f"J{n}X")
        return ids

    def key(self, gid, status, scenario, proc=(), dep=(), gl=(), note=""):
        self.w.key.append({"DonationID": gid or "", "Status": status, "StatusCode": status, "Scenario": scenario,
                           "ExpectedProcessorIDs": ",".join(p for p in proc if p), "ExpectedDepositIDs": ",".join(x for x in dep if x),
                           "ExpectedGLIDs": ",".join(gl), "ReviewerNote": note})

    def rate(self, ccy, d):
        return self.w.fx.get((ccy, d))

    # ---- Stripe per-transaction payouts (like the sample file)
    def stripe(self, scenario="clean", d=None, amount=None, **kw):
        w, rng = self.w, self.w.rng
        d = d or w.day()
        amount = amount or w.amount()
        ref = self.ref()
        gid = self.gift(d, amount, ref=ref, donor=kw.get("donor"))
        ch = self.charge(d, amount, ref=ref, pct=kw.get("pct", 0.03))
        lag = kw.get("lag", 1)
        dep_d = d + timedelta(days=lag)
        dep_amt = ch["Net"] + kw.get("dep_adjust", 0.0)
        bank_ref = kw.get("bank_ref", ref)
        did = self.deposit(dep_d, dep_amt, ref=bank_ref, desc=kw.get("desc", "STRIPE PAYMENT"))
        gl = self.post_gl(d, ref, amount, ch["Fee"])
        status = kw.get("status") or ("MATCHED" if lag <= 1 else "MATCHED_TIMING")
        if did is None:
            status = "IN_TRANSIT"
        self.key(gid, status, scenario, [ch["TxnID"]], [did] if did else [], gl, kw.get("note", ""))
        return gid, ch, did, ref

    def stripe_batched(self, d=None, amount=None, scenario="Batched payout", donor=None):
        w = self.w
        d = d or w.day()
        amount = amount or w.amount()
        ref = self.ref()
        gid = self.gift(d, amount, ref=ref, donor=donor)
        ch = self.charge(d, amount, ref=ref)
        gl = self.post_gl(d, ref, amount, ch["Fee"])
        w.batched.append((ch, d, gid, gl, scenario))
        return gid, ch

    def settle_batches(self, batch_sum_dates: set):
        w = self.w
        by_date = defaultdict(list)
        for item in w.batched:
            by_date[item[1]].append(item)
        for d, items in sorted(by_date.items()):
            pay_d = d + timedelta(days=1)
            if d in batch_sum_dates:
                po = ""
                desc = "STRIPE TRANSFER"
            else:
                po = f"po_{w.rng.randrange(16**8):08x}".upper()
                desc = f"STRIPE PAYOUT {po}"
            for ch, *_ in items:
                ch["PayoutID"] = po
            total = round(sum(ch["Net"] for ch, *_ in items), 2)
            did = self.deposit(pay_d, total, desc=desc)
            for ch, cd, gid, gl, scenario in items:
                sc = "Batched payout (no payout id)" if d in batch_sum_dates else scenario
                self.key(gid, "MATCHED" if did else "IN_TRANSIT", sc, [ch["TxnID"]], [did] if did else [], gl)


def generate(n_gifts: int = 3000, seed: int = 7, year: int = 2026, month: int = 9, out_dir: Path | None = None) -> dict:
    rng = random.Random(seed)
    end = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1))
    w = World(year, month, rng, period_end=end)
    g = Gen(w)
    # Documented daily FX rates (Bank of Canada style). AUD deliberately missing.
    for ccy, base in (("USD", 1.36), ("GBP", 1.82), ("EUR", 1.50)):
        r = base
        d0 = date(year, month, 1) - timedelta(days=7)
        for i in range((end - d0).days + 1):
            r = round(r * (1 + rng.uniform(-0.003, 0.003)), 4)
            w.fx[(ccy, d0 + timedelta(days=i))] = r

    scale = max(1, round(n_gifts / 3000))
    edge_count = 0

    def times(k):
        return k * scale

    # ---------------- Stripe edge cases --------------------------------------
    for _ in range(times(6)):
        g.stripe("Timing difference", d=w.day(1, 26), lag=rng.choice([2, 3]))
    for _ in range(times(4)):
        g.stripe("Unusual settlement delay (5 days)", d=w.day(1, 24), lag=5, note="Settled after 5 days - longer than the 3-day limit")
    for _ in range(times(4)):
        _, _, _, ref = g.stripe("Reference re-formatted in bank", d=w.day(1, 27), bank_ref="")
        w.bank[-1]["PaymentRef"] = rng.choice([ref.lower(), ref[:3] + "-" + ref[3:], " " + ref[:3] + " " + ref[3:] + " "])
    for _ in range(times(3)):
        a = w.unique_amount()
        gid, ch, did, ref = g.stripe("Reference alias in bank (FUP-)", d=w.day(1, 27), amount=a, bank_ref="")
        w.bank[-1]["PaymentRef"] = "FUP-00" + ref[3:]
    for _ in range(times(3)):
        a = w.unique_amount()
        g.stripe("Bank line without reference", d=w.day(1, 27), amount=a, bank_ref="", desc="STRIPE")
    for _ in range(times(1)):  # two identical charges, two identical unreferenced deposits
        d, a = w.day(3, 25), w.unique_amount()
        for _ in range(2):
            g.stripe("Interchangeable identical items", d=d, amount=a, bank_ref="", desc="STRIPE")
        both = w.key[-2]["ExpectedDepositIDs"] + "," + w.key[-1]["ExpectedDepositIDs"]
        w.key[-2]["ExpectedDepositIDs"] = w.key[-1]["ExpectedDepositIDs"] = both
    for _ in range(times(1)):  # two identical charges, only one unreferenced deposit
        d, a = w.day(3, 22), w.unique_amount()
        gid1, ch1, did, _ = g.stripe("Ambiguous - one deposit, two candidates", d=d, amount=a, bank_ref="", desc="STRIPE", status="AMBIGUOUS")
        ref2 = g.ref()
        gid2 = g.gift(d, a, ref=ref2)
        ch2 = g.charge(d, a, ref=ref2)
        gl2 = g.post_gl(d, ref2, a, ch2["Fee"])
        g.key(gid2, "AMBIGUOUS", "Ambiguous - one deposit, two candidates", [ch2["TxnID"]], [], gl2)
        w.key[-2]["ExpectedDepositIDs"] = ""
    for _ in range(times(4)):
        g.stripe("Fee anomaly (3.5% international card)", d=w.day(1, 27), amount=rng.choice([50, 100, 200, 250]), pct=0.035, status="FEE_ANOMALY")
    # duplicates
    for _ in range(times(3)):
        gid, ch, did, ref = g.stripe("Repeated processor row", d=w.day(1, 27), status="DUPLICATE")
        w.processor.append(dict(ch))
    for _ in range(times(2)):
        g.stripe("Repeated donation row", d=w.day(1, 27), status="DUPLICATE")
        w.donations.append(dict(w.donations[-1]))
    for _ in range(times(2)):
        g.stripe("Repeated bank row", d=w.day(1, 27), status="DUPLICATE")
        w.bank.append(dict(w.bank[-1]))
    for _ in range(times(2)):
        gid, ch, did, ref = g.stripe("Second gift record for one payment", d=w.day(1, 27), status="DUPLICATE")
        dup = dict(w.donations[-1])
        dup["GiftID"] = f"G{w.next('gift', 100000)}"
        w.donations.append(dup)
    for _ in range(times(2)):
        d, a, donor = w.day(1, 26), rng.choice([50, 100, 250]), donor_name(w.next('donor', 10000))
        g.stripe("Double charge - original", d=d, amount=a, donor=donor)
        g.stripe("Double charge - second charge", d=d, amount=a, donor=donor, status="DOUBLE_CHARGE")
    # missing records
    for _ in range(times(2)):
        d, a = w.day(1, 26), w.unique_amount()
        ref = g.ref()
        ch = g.charge(d, a, ref=ref)
        did = g.deposit(d + timedelta(days=1), ch["Net"], ref=ref, desc="STRIPE PAYMENT")
        gl = g.post_gl(d, ref, a, ch["Fee"])
        g.key("", "MISSING_DONATION", "Missing donation record", [ch["TxnID"]], [did], gl)
    for _ in range(times(3)):
        d, a = w.day(1, 25), w.amount()
        ref = g.ref()
        gid = g.gift(d, a, ref=ref)
        ch = g.charge(d, a, ref=ref)
        gl = g.post_gl(d, ref, a, ch["Fee"])
        g.key(gid, "MISSING_DEPOSIT", "Missing deposit", [ch["TxnID"]], [], gl)
    for _ in range(times(3)):
        g.stripe("Month-end cut-off", d=date(year, month, end.day - rng.choice([0, 0, 1])), lag=rng.choice([1, 2]) if True else 1,
                 note="Collected at month end; deposit lands next month")
        if w.key[-1]["Status"] != "IN_TRANSIT":
            w.key[-1]["Scenario"] = "Month-end cut-off (deposited in period)"
    for _ in range(times(2)):
        d, a = w.day(1, 25), w.unique_amount()
        ref = g.ref()
        gid = g.gift(d, a, ref=ref)
        gl = g.post_gl(d, ref, a, round(a * 0.03, 2))
        g.key(gid, "MISSING_PROCESSOR", "Gift with no processor payment", [], [], gl)
    # refunds / disputes
    for kind in ("partial", "full", "multiple", "over"):
        for i in range(times(2 if kind != "over" else 1)):
            d, a = w.day(1, 24), rng.choice([75, 100, 150, 200])
            ref = g.ref()
            gid = g.gift(d, a, ref=ref)
            ch = g.charge(d, a, ref=ref)
            amts = {"partial": [round(a * 0.4)], "full": [a], "multiple": [round(a * 0.25), round(a * 0.25)], "over": [a, 20]}[kind]
            rd = d + timedelta(days=1)
            rids = [g.refund(rd, x, "CAD", ref) for x in amts]
            did = g.deposit(d + timedelta(days=2), ch["Net"] - sum(amts), ref=ref, desc="STRIPE PAYMENT")
            post_refund = i % 2 == 0
            gl = g.post_gl(d, ref, a, ch["Fee"], refund=sum(amts) if post_refund else 0)
            g.key(gid, "REFUND", f"Refund ({kind})" + ("" if post_refund else " - GL reversal not posted"), [ch["TxnID"]], [did], gl)
    for _ in range(times(2)):
        d, a = w.day(1, 20), rng.choice([100, 250, 500])
        ref = g.ref()
        gid = g.gift(d, a, ref=ref)
        ch = g.charge(d, a, ref=ref)
        dd = d + timedelta(days=rng.randint(3, 6))
        tid = f"DP{w.next('dispute', 600000)}"
        w.processor.append({"TxnID": tid, "Processor": "Stripe", "Date": dd.isoformat(), "Gross": -a, "Fee": 15.0, "Net": -(a + 15.0),
                            "Currency": "CAD", "PaymentRef": ref, "Type": "Dispute", "PayoutID": ""})
        d1 = g.deposit(d + timedelta(days=1), ch["Net"], ref=ref, desc="STRIPE PAYMENT")
        d2 = g.deposit(dd + timedelta(days=1), -(a + 15.0), ref=ref, desc="STRIPE DISPUTE DEBIT")
        gl = g.post_gl(d, ref, a, ch["Fee"], refund=a, extra_fee=15.0)
        g.key(gid, "CHARGEBACK", "Chargeback / dispute", [ch["TxnID"]], [d1, d2], gl)
    # FX
    for kind in ("within", "outside", "gl_usd", "no_rate"):
        for _ in range(times(3 if kind == "within" else 2)):
            ccy = "AUD" if kind == "no_rate" else rng.choice(["USD", "USD", "GBP", "EUR"])
            d, a = w.day(1, 26), float(rng.choice([25, 50, 100, 200]))
            ref = g.ref()
            gid = g.gift(d, a, ccy=ccy, ref=ref)
            ch = g.charge(d, a, ccy=ccy, ref=ref)
            rate = g.rate(ccy, d + timedelta(days=1)) or 0.92
            applied = rate * (1 + (rng.uniform(-0.004, 0.004) if kind != "outside" else rng.choice([-1, 1]) * rng.uniform(0.025, 0.035)))
            did = g.deposit(d + timedelta(days=1), ch["Net"] * applied, ref=ref, desc="STRIPE PAYMENT FX")
            gl = g.post_gl(d, ref, a, ch["Fee"], ccy=ccy) if kind == "gl_usd" else g.post_gl(d, ref, a * applied, ch["Fee"] * applied)
            g.key(gid, "FX", {"within": "FX - rate within tolerance", "outside": "FX - rate outside tolerance",
                              "gl_usd": "FX - GL posted in foreign currency", "no_rate": "FX - no documented rate"}[kind],
                  [ch["TxnID"]], [did], gl)
    # data entry problems
    for _ in range(times(2)):
        d = w.day(1, 26)
        a = rng.choice([125.0, 152.0, 75.0, 1500.0])
        typo = {125.0: 152.0, 152.0: 125.0, 75.0: 57.0, 1500.0: 150.0}[a]
        ref = g.ref()
        gid = g.gift(d, typo, ref=ref)
        ch = g.charge(d, a, ref=ref)
        did = g.deposit(d + timedelta(days=1), ch["Net"], ref=ref, desc="STRIPE PAYMENT")
        gl = g.post_gl(d, ref, a, ch["Fee"])
        g.key(gid, "AMOUNT_MISMATCH", "Gift amount keyed wrongly", [ch["TxnID"]], [did], gl)
    for _ in range(times(2)):
        d, a = w.day(1, 26), w.unique_amount()
        ref = g.ref()
        bad = ref[:5] + "O" + ref[6:]  # letter O instead of zero / digit
        gid = g.gift(d, a, ref=bad)
        ch = g.charge(d, a, ref=ref)
        did = g.deposit(d + timedelta(days=1), ch["Net"], ref=ref, desc="STRIPE PAYMENT")
        gl = g.post_gl(d, ref, a, ch["Fee"])
        g.key(gid, "MATCHED", "Reference typo in donor system", [ch["TxnID"]], [did], gl)
    for _ in range(times(2)):
        g.stripe("Deposit short by $0.50", d=w.day(1, 27), dep_adjust=-0.50, status="DEPOSIT_VARIANCE")
    for _ in range(times(2)):
        g.stripe("One-cent rounding difference (exact-cent policy: a person checks it)", d=w.day(1, 27), dep_adjust=rng.choice([-0.01, 0.01]), status="DEPOSIT_VARIANCE")
    # GL problems
    for kind in ("missing", "wrong", "double"):
        for _ in range(times(2)):
            d, a = w.day(1, 27), w.amount()
            ref = g.ref()
            gid = g.gift(d, a, ref=ref)
            ch = g.charge(d, a, ref=ref)
            did = g.deposit(d + timedelta(days=1), ch["Net"], ref=ref, desc="STRIPE PAYMENT")
            gl = []
            if kind == "wrong":
                gl = g.post_gl(d, ref, a + rng.choice([10, 100, -5]), ch["Fee"])
            elif kind == "double":
                gl = g.post_gl(d, ref, a, ch["Fee"]) + g.post_gl(d, ref, a, 0, skip=("F",))
            g.key(gid, "GL_ISSUE", {"missing": "GL entry missing", "wrong": "GL revenue amount wrong", "double": "GL revenue posted twice"}[kind],
                  [ch["TxnID"]], [did], gl)
    for _ in range(times(2)):
        d = w.day(1, 27)
        ref = f"PAY{rng.randint(100, 999)}X"
        n = w.next("gl", 100000)
        w.gl.append({"JournalID": f"J{n}M", "Date": d.isoformat(), "Account": "Donation Revenue", "Amount": float(rng.choice([250, 400, 1200])),
                     "Currency": "CAD", "PaymentRef": ref})
        g.key("", "GL_ISSUE", "Manual journal with no source", [], [], [f"J{n}M"])
    # fraud / risk
    for _ in range(times(1)):
        d, donor = w.day(3, 25), donor_name(w.next('donor', 10000))
        for i in range(rng.randint(5, 7)):
            g.stripe("Card testing (many tiny gifts)", d=d, amount=float(rng.choice([1, 2, 3])), donor=donor, status="UNUSUAL")
    for _ in range(times(1)):
        d, a = w.day(1, 20), 2500.0
        ref = g.ref()
        gid = g.gift(d, a, ref=ref)
        ch = g.charge(d, a, ref=ref)
        rid = g.refund(d + timedelta(days=2), a, "CAD", ref)
        did = g.deposit(d + timedelta(days=3), ch["Net"] - a, ref=ref, desc="STRIPE PAYMENT")
        gl = g.post_gl(d, ref, a, ch["Fee"], refund=a)
        g.key(gid, "REFUND", "Large gift refunded within days (fraud signal)", [ch["TxnID"]], [did], gl)
    for _ in range(times(1)):
        g.stripe("Major gift (sign-off required)", d=w.day(1, 27), amount=12000.0)
    for desc, amt in (("INTEREST PAID", 18.42), ("FOUNDATION GRANT - BLUE RIVER FDN", 15000.0), ("MISC DEPOSIT BRANCH 0442", 300.0)):
        did = g.deposit(w.day(2, 28), amt, desc=desc)
        g.key("", "UNIDENTIFIED_DEPOSIT", "Unidentified bank deposit", [], [did], [])

    edge_gifts = len(w.donations)

    # ---------------- Stripe batched payouts ---------------------------------
    remaining = max(0, n_gifts - edge_gifts)
    mix = {"stripe": 0.36, "batched": 0.34, "ch": 0.12, "pad": 0.10, "chq": 0.04, "etr": 0.04}
    counts = {k: int(remaining * v) for k, v in mix.items()}
    counts["stripe"] += remaining - sum(counts.values())

    batch_sum_dates = {date(year, month, 8), date(year, month, 19)}
    for _ in range(counts["batched"]):
        g.stripe_batched()
    for _ in range(counts["stripe"]):
        d = w.day()
        g.stripe("Clean match", d=d)

    # ---------------- CanadaHelps (disbursed on the 25th for the 1st-15th) -------
    ch_items = []
    variance_victim = None
    for i in range(counts["ch"]):
        d = w.day()
        a = w.amount()
        ref = f"CH{w.next('chref', 300000)}"
        gid = g.gift(d, a, channel="CanadaHelps", ref=ref)
        disb = "CHD-%04d-%02dA" % (year, month) if d.day <= 15 else "CHD-%04d-%02dB" % (year, month)
        fee = _fee(a, 0.04)
        gl = g.post_gl(d, ref, a, fee)
        if disb.endswith("A") and variance_victim is None and i > 5:
            variance_victim = (gid, a, fee, gl)
            g.key(gid, "MISSING_PROCESSOR", "CanadaHelps export missing a row", [], [], gl)
            continue
        row = g.charge(d, a, ref=ref, processor="CanadaHelps", pct=0.04, payout=disb)
        ch_items.append((row, gid, gl, disb))
    disb_a = [x for x in ch_items if x[3].endswith("A")]
    total_a = round(sum(x[0]["Net"] for x in disb_a) + (variance_victim[1] - variance_victim[2] if variance_victim else 0), 2)
    did_a = g.deposit(date(year, month, 25), total_a, desc=f"CANADAHELPS DISBURSEMENT CHD-{year:04d}-{month:02d}A")
    for row, gid, gl, disb in ch_items:
        if disb.endswith("A"):
            g.key(gid, "MATCHED", "CanadaHelps disbursement", [row["TxnID"]], [did_a], gl)
        else:
            g.key(gid, "IN_TRANSIT", "CanadaHelps - disbursed next month", [row["TxnID"]], [], gl)
    if variance_victim:
        g.key("", "PAYOUT_VARIANCE", "CanadaHelps payout does not equal its items", [], [did_a], [])

    # ---------------- PAD monthly draw on the 15th -------------------------------
    draw = date(year, month, 15)
    pad_rows = []
    for i in range(counts["pad"]):
        a = float(rng.choice([10, 15, 20, 25, 30, 50]))
        ref = g.ref()
        gid = g.gift(draw, a, channel="PAD", ref=ref)
        row = g.charge(draw, a, ref=ref, processor="PAD", pct=0.0, fixed=0.25, payout=f"PADB-{month:02d}15")
        pad_rows.append((row, gid, ref, a))
    did_pad = g.deposit(draw + timedelta(days=2), round(sum(r[0]["Net"] for r in pad_rows), 2), desc=f"PAD SETTLEMENT PADB-{month:02d}15")
    nsf = set(rng.sample(range(len(pad_rows)), min(len(pad_rows), times(3)))) if pad_rows else set()
    for i, (row, gid, ref, a) in enumerate(pad_rows):
        if i in nsf:
            rdid = g.deposit(draw + timedelta(days=6), -a, ref=ref, desc=f"PAD RETURN NSF {ref}")
            gl = g.post_gl(draw, ref, a, row["Fee"], refund=a if i % 2 == 0 else 0)
            g.key(gid, "PAD_RETURN", "PAD returned (NSF)", [row["TxnID"]], [did_pad, rdid], gl)
        else:
            gl = g.post_gl(draw, ref, a, row["Fee"])
            g.key(gid, "MATCHED", "PAD monthly draw", [row["TxnID"]], [did_pad], gl)

    # ---------------- Cheques ----------------------------------------------------
    names = [(f, l) for f in FIRST for l in LAST]
    rng.shuffle(names)
    used_last = set()
    for i in range(counts["chq"]):
        d = w.day(1, 22) if i % 25 == 3 else w.day(1, 26)
        a = float(rng.choice([50, 100, 200, 250, 500, 1000]))
        no = w.next("chq", 4000)
        f, l = names.pop()
        gid = g.gift(d, a, channel="Cheque", ref=f"CHQ-{no}", donor=f"{f} {l}")
        if i % 25 == 3:
            gl = g.post_gl(d, f"CHQ-{no}", a)
            g.key(gid, "MISSING_DEPOSIT", "Cheque recorded but not deposited", [], [], gl)
            continue
        did = g.deposit(d + timedelta(days=rng.choice([1, 2])), a, desc=f"MOBILE DEPOSIT CHQ#{no}")
        gl = g.post_gl(d, f"CHQ-{no}", a)
        g.key(gid, "MATCHED", "Cheque (reference in bank narrative)", [], [did], gl)

    # ---------------- E-transfers (matched by amount, date and donor name) ------
    etr_amounts = set()
    for i in range(counts["etr"]):
        d = w.day(1, 27)
        while True:
            f = rng.choice(FIRST)
            l = rng.choice(LAST) if len(used_last) < 40 else f"{rng.choice(LAST)}-{rng.choice(LAST)}"
            if l not in used_last and len(set(l.split("-"))) == len(l.split("-")):
                used_last.add(l)
                break
        a = float(rng.choice([25, 50, 75, 100, 150, 200, 300]))
        while (a, d.isocalendar()[1]) in etr_amounts:
            a += 5
        etr_amounts.add((a, d.isocalendar()[1]))
        eref = f"ETR-{w.next('etr', 7000)}"
        gid = g.gift(d, a, channel="E-transfer", donor=f"{f} {l}", ref=eref)
        style = rng.choice(["full", "initial", "last_first"])
        nm = {"full": f"{f} {l}".upper(), "initial": f"{f[0]} {l}".upper(), "last_first": f"{l}, {f}".upper()}[style]
        did = g.deposit(d + timedelta(days=rng.choice([0, 1])), a, desc=f"INTERAC E-TRF FROM {nm}")
        gl = g.post_gl(d, eref, a)
        g.key(gid, "MATCHED", "E-transfer (name + amount)", [], [did], gl)
    for nick, real, other in NICK_PAIRS[: max(1, min(4, scale * 2))]:
        d = w.day(3, 24)
        last = rng.choice(["Okafor", "Lindgren", "Marchetti", "Szabo"])
        a = 120.5 + (len(w.key) % 40)
        r1, r2 = f"ETR-{w.next('etr', 7000)}", f"ETR-{w.next('etr', 7000)}"
        gid1 = g.gift(d, a, channel="E-transfer", donor=f"{real} {last}", ref=r1)
        gid2 = g.gift(d, a, channel="E-transfer", donor=f"{other} {last}", ref=r2)
        did = g.deposit(d + timedelta(days=1), a, desc=f"INTERAC E-TRF FROM {nick} {last.upper()}")
        gl1, gl2 = g.post_gl(d, r1, a), g.post_gl(d, r2, a)
        g.key(gid1, "AMBIGUOUS", "E-transfer: nickname - AI resolves", [], [did], gl1, note=f"{nick} is a nickname for {real}")
        g.key(gid2, "AMBIGUOUS", "E-transfer: nickname - other candidate", [], [], gl2)

    g.settle_batches(batch_sum_dates)

    # ---------------- shuffle so files look like real exports -------------------
    for lst, k in ((w.donations, "Date"), (w.processor, "Date"), (w.bank, "Date"), (w.gl, "Date")):
        rng.shuffle(lst)
        lst.sort(key=lambda r: r[k])
    out = {"donations": w.donations, "processor": w.processor, "bank": w.bank, "gl": w.gl, "key": w.key,
           "fx": [{"Date": d.isoformat(), "Currency": c, "RateToCAD": r} for (c, d), r in sorted(w.fx.items(), key=lambda x: (x[0][1], x[0][0]))],
           "assumptions": {"gifts": len(w.donations), "period": f"{year}-{month:02d}", "seed": seed,
                           "currencies": sorted({x["Currency"] for x in w.donations}),
                           "channels": dict(sorted(((c, sum(1 for x in w.donations if x["Channel"] == c)) for c in {x["Channel"] for x in w.donations})))}}
    if out_dir:
        write(out, Path(out_dir), f"synthetic_{year}{month:02d}_{n_gifts}")
    return out


SHEETS = [("Donations", "donations"), ("Processor", "processor"), ("Bank", "bank"), ("GL", "gl"), ("FXRates", "fx"), ("AnswerKey", "key")]


def write(data: dict, out_dir: Path, stem: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, k in SHEETS:
        ws = wb.create_sheet(title)
        rows = data[k]
        if not rows:
            continue
        ws.append(list(rows[0].keys()))
        for r in rows:
            ws.append(list(r.values()))
    xlsx = out_dir / f"{stem}.xlsx"
    wb.save(xlsx)
    csv_dir = out_dir / f"{stem}_csv"
    csv_dir.mkdir(exist_ok=True)
    for title, k in SHEETS:
        rows = data[k]
        if rows:
            with open(csv_dir / f"{title.lower()}.csv", "w", newline="") as f:
                wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                wr.writeheader()
                wr.writerows(rows)
    return xlsx


def daily_slices(data: dict, cutoff_days=(10, 20, 30), year: int = 2026, month: int = 9, fix_typos: bool = True) -> list[tuple[str, dict]]:
    """Cumulative 'as of' exports, as a team would download them day by day.

    Day 1 holds everything dated up to the first cut-off, day 2 up to the second, and so on.
    From day 2 the donor-system export carries corrected amounts for gifts that were keyed
    wrongly (a person fixed them in the CRM) - those rows replace the earlier versions on import.
    """
    proc_gross = {p["TxnID"]: p["Gross"] for p in data["processor"]}
    typo_fix = {}
    for k in data["key"]:
        if k["Scenario"] == "Gift amount keyed wrongly" and k["DonationID"]:
            typo_fix[k["DonationID"]] = proc_gross.get(k["ExpectedProcessorIDs"])
    out = []
    for i, day in enumerate(cutoff_days):
        cut = date(year, month, day).isoformat()
        sl = {k: [dict(r) for r in data[k] if r.get("Date", "") <= cut] for k in ("donations", "processor", "bank", "gl")}
        sl["fx"] = data["fx"]
        if fix_typos and i >= 1:
            for g in sl["donations"]:
                if g["GiftID"] in typo_fix and typo_fix[g["GiftID"]]:
                    g["Amount"] = typo_fix[g["GiftID"]]
        if i == len(cutoff_days) - 1:
            key = [dict(k) for k in data["key"]]
            if fix_typos:
                for k in key:
                    if k["DonationID"] in typo_fix:
                        k["Status"] = k["StatusCode"] = "MATCHED"
                        k["Scenario"] = "Gift amount keyed wrongly - corrected in a later export"
            sl["key"] = key
        else:
            sl["key"] = []
        out.append((cut, sl))
    return out


def write_slice(sl: dict, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, k in SHEETS:
        rows = sl.get(k) or []
        if not rows:
            continue
        ws = wb.create_sheet(title)
        ws.append(list(rows[0].keys()))
        for r in rows:
            ws.append(list(r.values()))
    p = out_dir / name
    wb.save(p)
    return p
