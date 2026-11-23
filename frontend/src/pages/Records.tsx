import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileSpreadsheet, Search, X } from "lucide-react";
import { api } from "../api";
import { useFetch } from "../store";
import { Money, PageHeader, Seg, SourceBadge, Spinner, StatusChip, ChannelBadge } from "../components/ui";
import { SOURCE, SourceKey } from "../theme";

type Src = SourceKey | "all";
const COLS: Record<Src, [string, string][]> = {
  all: [["source", "Source"], ["nid", "ID"], ["date", "Date"], ["payment_ref", "Reference"], ["detail", "Details"]],
  gift: [["nid", "Gift ID"], ["date", "Date"], ["donor", "Donor"], ["channel", "Channel"], ["payment_ref", "Reference"]],
  proc: [["nid", "Txn ID"], ["processor", "Processor"], ["type", "Type"], ["date", "Date"], ["payment_ref", "Reference"], ["payout_id", "Payout"]],
  bank: [["nid", "Deposit ID"], ["date", "Date"], ["payment_ref", "Reference"], ["description", "Description"]],
  gl: [["nid", "Journal ID"], ["date", "Date"], ["account", "Account"], ["payment_ref", "Reference"]],
};

export default function Records() {
  const [src, setSrc] = useState<Src>("all");
  const [q, setQ] = useState("");
  const [qq, setQq] = useState("");
  const [offset, setOffset] = useState(0);
  const nav = useNavigate();
  useEffect(() => { const t = setTimeout(() => { setQq(q.trim()); setOffset(0); }, 300); return () => clearTimeout(t); }, [q]);  // search as you type
  const { data } = useFetch<any>(`/api/records?${api.qs({ source: src, q: qq, limit: 200, offset })}`);
  // When the open tab has no hits but another source does, jump there.
  useEffect(() => {
    const c = data?.counts;
    if (c && src !== "all" && !c[src]) {
      const other = (Object.keys(SOURCE) as SourceKey[]).find((k) => c[k] > 0);
      if (other) setSrc(other);
    }
  }, [data?.counts]);
  return (
    <div>
      <PageHeader title="All records" subtitle="Every gift, Stripe / processor, bank and ledger row that was imported - unchanged, with the file and row it came from and the item it belongs to. Repeated rows are kept and shown, never silently dropped." />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Seg value={src as any} onChange={(v) => { setSrc(v as Src); setOffset(0); }} options={[
          { value: "all", label: <span className="px-1 text-sm font-medium">All</span>, count: data?.counts ? data.counts.all ?? Object.values(data.counts).reduce((a: number, b: any) => a + b, 0) : undefined },
          ...(Object.keys(SOURCE) as SourceKey[]).map((k) => ({ value: k, label: <SourceBadge src={k} />, count: data?.counts ? data.counts[k] : undefined }))]} />
        <form className="relative" onSubmit={(e) => e.preventDefault()}>
          <Search size={14} className="absolute left-2.5 top-2.5 text-muted" />
          <input className="input w-80 pl-8" placeholder="Search an ID, reference, donor, description or amount" value={q} onChange={(e) => setQ(e.target.value)} />
          {q && <button type="button" className="absolute right-2 top-2.5 text-muted hover:text-ink" onClick={() => setQ("")} aria-label="Clear search"><X size={14} /></button>}
        </form>
        <span className="text-sm text-ink2">{data ? `${data.total.toLocaleString()} rows` : ""}</span>
      </div>
      <div className="card overflow-hidden">
        {!data ? <Spinner /> : (
          <div className="max-h-[calc(100vh-240px)] overflow-auto">
            <table className="w-full">
              <thead><tr>
                {COLS[src].map(([, l]) => <th key={l} className="th">{l}</th>)}
                <th className="th text-right">{src === "proc" ? "Gross / fee / net" : "Amount"}</th><th className="th">Reconciliation item</th><th className="th">Original location</th>
              </tr></thead>
              <tbody>
                {data.items.map((r: any) => (
                  <tr key={r.uid} className={r.case ? "cursor-pointer hover:bg-surface" : ""} onClick={() => r.case && nav(`/case/${r.case.id}`)}>
                    {COLS[src].map(([k]) => <td key={k} className={`td text-xs ${k === "nid" || k === "payment_ref" ? "font-mono" : ""}`}>{k === "channel" ? <ChannelBadge channel={r[k]} /> : k === "source" ? <SourceBadge src={r.source} /> : r[k] || ""}</td>)}
                    <td className="td whitespace-nowrap text-right text-sm">
                      {src === "proc" ? <span className="num text-xs"><Money v={r.gross} /> / <Money v={r.fee} /> / <Money v={r.net} /> {r.currency}</span> : <Money v={r.amount} ccy={r.currency} />}
                    </td>
                    <td className="td">{r.case ? <div className="flex items-center gap-1.5"><StatusChip code={r.case.status} size="xs" />{r.case.role === "duplicate" && <span className="text-[11px] text-[#7a5200]">repeated row</span>}</div> : <span className="text-xs text-muted">–</span>}</td>
                    <td className="td whitespace-nowrap text-xs text-ink2"><span className="inline-flex items-center gap-1.5"><FileSpreadsheet size={12} />{r.file_name}
                      <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] font-medium ring-1 ring-line">{r.sheet}</span><span className="text-muted">row {r.row_number}</span></span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > 200 && (
          <div className="flex justify-end gap-2 border-t border-line p-2">
            <button className="btn-outline" disabled={offset === 0} onClick={() => setOffset(offset - 200)}>Previous</button>
            <button className="btn-outline" disabled={offset + 200 >= data.total} onClick={() => setOffset(offset + 200)}>Next</button>
          </div>
        )}
      </div>
    </div>
  );
}
