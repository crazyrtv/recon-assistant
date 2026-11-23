"""Load canonical records, normalise references and detect duplicate rows."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Rec:
    uid: str
    source: str               # gift | proc | bank | gl
    nid: str
    date: Optional[date]
    currency: str
    ref_raw: str = ""
    ref: Optional[str] = None
    ref_method: str = ""      # exact | normalized | alias | extracted
    amount: float = 0.0       # gift amount / bank amount / gl amount
    gross: float = 0.0
    fee: float = 0.0
    net: float = 0.0
    type: str = ""            # processor: Charge | Refund | Dispute | Return
    processor: str = ""
    payout: str = ""
    donor: str = ""
    channel: str = ""
    description: str = ""
    account: str = ""
    file: str = ""
    sheet: str = ""
    row: int = 0
    dup_of: Optional[str] = None
    dup_kind: Optional[str] = None
    flags: list = field(default_factory=list)
    bad: dict = field(default_factory=dict)   # source values that could not be read (e.g. "2026-02-30", "not-a-number")

    def brief(self) -> dict:
        d = {"uid": self.uid, "source": self.source, "id": self.nid,
             "date": self.date.isoformat() if self.date else None, "currency": self.currency,
             "ref": self.ref_raw, "file": self.file, "sheet": self.sheet, "row": self.row}
        if self.source == "gift":
            d.update(amount=self.amount, donor=self.donor, channel=self.channel)
        elif self.source == "proc":
            d.update(gross=self.gross, fee=self.fee, net=self.net, type=self.type, processor=self.processor, payout=self.payout)
        elif self.source == "bank":
            d.update(amount=self.amount, description=self.description, payout=self.payout)
        else:
            d.update(amount=self.amount, account=self.account)
        if self.dup_of:
            d.update(dup_of=self.dup_of, dup_kind=self.dup_kind)
        if self.bad:
            d.update(bad=self.bad)
        return d

    def content_sig(self) -> tuple:
        return (self.source, self.nid, self.date, self.currency, self.ref_raw.upper(), self.amount, self.gross,
                self.fee, self.net, self.type, self.processor, self.payout, self.donor, self.channel,
                self.description, self.account)


def _d(s):
    return date.fromisoformat(s) if s else None


def simple_ref(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (raw or "").upper())


def norm_ref(raw: str, params: dict) -> tuple[Optional[str], str]:
    """Return (normalised reference, method)."""
    if not raw or not str(raw).strip():
        return None, ""
    upper = str(raw).strip().upper()
    s = simple_ref(upper)
    if not s:
        return None, ""
    for a in params["reference"].get("aliases", []):
        try:
            new = re.sub(a["pattern"], a["replace"], s)
        except re.error:
            continue
        if new != s:
            return new, "alias"
    return s, "exact" if s == upper else "normalized"


def extract_ref(text: str, params: dict) -> Optional[str]:
    up = (text or "").upper()
    for p in params["reference"]["extract_patterns"]:
        m = re.search(p, up)
        if m:
            return simple_ref(m.group(0))
    return None


def extract_payout(text: str, params: dict) -> str:
    up = (text or "").upper()
    for p in params["reference"]["payout_patterns"]:
        m = re.search(p, up)
        if m:
            return m.group(0)
    return ""


def load(conn, params: dict) -> dict[str, list[Rec]]:
    def q(sql):
        return [dict(r) for r in conn.execute(sql).fetchall()]

    join = "JOIN source_row s ON s.id = t.source_row_id"
    out: dict[str, list[Rec]] = {"gift": [], "proc": [], "bank": [], "gl": []}
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM donation t {join} WHERE t.active = 1 ORDER BY t.date, t.nid, t.id"):
        out["gift"].append(Rec(uid=r["uid"], source="gift", nid=r["nid"], date=_d(r["date"]), currency=r["currency"] or "CAD",
                               ref_raw=r["payment_ref"] or "", amount=r["amount"] or 0.0, donor=r["donor"] or "",
                               channel=r["channel"] or "", file=r["file_name"], sheet=r["sheet"], row=r["row_number"]))
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM processor_txn t {join} WHERE t.active = 1 ORDER BY t.date, t.nid, t.id"):
        out["proc"].append(Rec(uid=r["uid"], source="proc", nid=r["nid"], date=_d(r["date"]), currency=r["currency"] or "CAD",
                               ref_raw=r["payment_ref"] or "", gross=r["gross"] or 0.0, fee=r["fee"] or 0.0, net=r["net"] or 0.0,
                               type=(r["type"] or "Charge").title(), processor=r["processor"] or "", payout=(r["payout_id"] or "").upper(),
                               file=r["file_name"], sheet=r["sheet"], row=r["row_number"]))
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM bank_txn t {join} WHERE t.active = 1 ORDER BY t.date, t.nid, t.id"):
        out["bank"].append(Rec(uid=r["uid"], source="bank", nid=r["nid"], date=_d(r["date"]), currency=r["currency"] or "CAD",
                               ref_raw=r["payment_ref"] or "", amount=r["amount"] or 0.0, description=r["description"] or "",
                               file=r["file_name"], sheet=r["sheet"], row=r["row_number"]))
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM gl_entry t {join} WHERE t.active = 1 ORDER BY t.date, t.nid, t.id"):
        out["gl"].append(Rec(uid=r["uid"], source="gl", nid=r["nid"], date=_d(r["date"]), currency=r["currency"] or "CAD",
                             ref_raw=r["payment_ref"] or "", amount=r["amount"] or 0.0, account=r["account"] or "",
                             file=r["file_name"], sheet=r["sheet"], row=r["row_number"]))
    bad = {}
    for t in ("donation", "processor_txn", "bank_txn", "gl_entry"):
        for r in q(f"SELECT uid, bad_json FROM {t} WHERE active = 1 AND bad_json IS NOT NULL"):
            bad[r["uid"]] = json.loads(r["bad_json"])
    bank_payout = {r["uid"]: r["payout_id"] for r in q("SELECT uid, payout_id FROM bank_txn WHERE active = 1 AND payout_id IS NOT NULL AND payout_id != ''")}
    gl_payout = {r["uid"]: r["payout_id"] for r in q("SELECT uid, payout_id FROM gl_entry WHERE active = 1 AND payout_id IS NOT NULL AND payout_id != ''")}
    # Payout membership from a PayoutItems sheet (charge -> payout), when the processor export does not carry it.
    member = defaultdict(set)
    for r in q("SELECT payout_id, stripe_id FROM payout_item WHERE active = 1"):
        if r["stripe_id"] and r["payout_id"]:
            member[r["stripe_id"]].add(r["payout_id"])
    for src, lst in out.items():
        for r in lst:
            r.bad = bad.get(r.uid, {})
            if src == "proc" and not r.payout and len(member.get(r.nid, ())) == 1:
                r.payout = next(iter(member[r.nid])).upper()
            elif src == "bank" and bank_payout.get(r.uid):
                r.payout = bank_payout[r.uid].upper()
            elif src == "gl" and gl_payout.get(r.uid):
                r.payout = gl_payout[r.uid].upper()
    normalise(out, params)
    dedupe(out)
    return out


@dataclass
class PayoutBook:
    """Payout-level evidence: the processor's payout records, their item lists and the FX evidence they cite."""
    payouts: dict = field(default_factory=dict)    # PAYOUTID -> row
    items: dict = field(default_factory=dict)      # PAYOUTID -> [item rows]
    fx: dict = field(default_factory=dict)         # FXRATEID -> [evidence rows]

    def __bool__(self):
        return bool(self.payouts)


def load_payouts(conn) -> PayoutBook:
    q = lambda sql: [dict(r) for r in conn.execute(sql).fetchall()]
    book = PayoutBook()
    src = "JOIN source_row s ON s.id = t.source_row_id"
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM payout t {src} WHERE t.active = 1 ORDER BY t.id"):
        r["bad"] = json.loads(r["bad_json"]) if r.get("bad_json") else {}
        book.payouts.setdefault((r["nid"] or "").upper(), r)
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM payout_item t {src} WHERE t.active = 1 ORDER BY t.id"):
        r["bad"] = json.loads(r["bad_json"]) if r.get("bad_json") else {}
        book.items.setdefault((r["payout_id"] or "").upper(), []).append(r)
    for r in q(f"SELECT t.*, s.file_name, s.sheet, s.row_number FROM fx_evidence t {src} WHERE t.active = 1 ORDER BY t.id"):
        r["bad"] = json.loads(r["bad_json"]) if r.get("bad_json") else {}
        book.fx.setdefault((r["nid"] or "").upper(), []).append(r)
    return book


def normalise(recs: dict[str, list[Rec]], params: dict) -> None:
    for src, lst in recs.items():
        for r in lst:
            r.ref, r.ref_method = norm_ref(r.ref_raw, params)
            if src == "bank":
                if not r.ref:
                    ex = extract_ref(r.description, params)
                    if ex:
                        r.ref, r.ref_method = norm_ref(ex, params)
                        r.ref_method = "extracted" if r.ref_method in ("exact", "normalized") else r.ref_method
                r.payout = r.payout or extract_payout(r.description, params)


def dedupe(recs: dict[str, list[Rec]]) -> None:
    """Mark repeated rows. Duplicates stay visible but are excluded from totals."""
    for src, lst in recs.items():
        by_nid: dict[str, list[Rec]] = defaultdict(list)
        for r in lst:
            by_nid[r.nid].append(r)
        for nid, group in by_nid.items():
            if len(group) < 2:
                continue
            first_by_sig: dict[tuple, Rec] = {}
            sigs = set()
            for r in group:
                sig = r.content_sig()
                sigs.add(sig)
                if sig in first_by_sig:
                    r.dup_of, r.dup_kind = first_by_sig[sig].uid, "repeated_row"
                else:
                    first_by_sig[sig] = r
            if len(sigs) > 1:
                for r in group:
                    if not r.dup_of:
                        r.flags.append({"code": "id_conflict", "severity": "high",
                                        "label": f"ID {nid} appears with different values",
                                        "detail": "Two rows share an ID but disagree on content - one may have been edited."})
    # Two different gift records for the same payment reference and amount.
    seen: dict[tuple, Rec] = {}
    for g in recs["gift"]:
        if g.dup_of or not g.ref:
            continue
        k = (g.ref, round(g.amount, 2), g.currency)
        if k in seen and seen[k].nid != g.nid:
            g.dup_of, g.dup_kind = seen[k].uid, "duplicate_gift_record"
        else:
            seen.setdefault(k, g)
