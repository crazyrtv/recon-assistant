import { useState } from "react";
import { Download, HeartHandshake, Repeat, ShieldCheck, Users } from "lucide-react";
import { getWs } from "../api";
import { useFetch } from "../store";
import { Empty, PageHeader, Seg, Spinner, ChannelBadge } from "../components/ui";
import { fmtInt, fmtMoney } from "../theme";

// Who to thank and steward. Trusted = gives regularly AND every gift reconciled cleanly.
const GROUP = {
  trusted: { label: "Trusted", color: "#0ca30c", icon: ShieldCheck, text: "Gives regularly; every gift reconciled cleanly" },
  recurring: { label: "Recurring", color: "#2a78d6", icon: Repeat, text: "Gives regularly; a gift is still being checked" },
  needs_care: { label: "Needs care", color: "#c98500", icon: HeartHandshake, text: "A refund, dispute, failed debit or risk signal" },
  one_off: { label: "One-off", color: "#8a8985", icon: Users, text: "One gift so far" },
} as const;
type G = keyof typeof GROUP;

export default function Donors() {
  const { data } = useFetch<any>("/api/donors");
  const [seg, setSeg] = useState<G | "all">("trusted");
  const [q, setQ] = useState("");
  if (!data) return <Spinner />;
  const ws = getWs();
  const norm = (x: string) => x.toLowerCase().replace(/[^a-z0-9]/g, "");
  // Searching looks across every group, ignoring spaces, dashes and case.
  const rows = data.donors.filter((d: any) => (q ? norm(d.donor).includes(norm(q)) : seg === "all" || d.segment === seg));
  const dl = (fmt: string) => `/api/donors?ws=${encodeURIComponent(ws)}&format=${fmt}&segment=${seg === "all" ? "all" : seg}`;
  return (
    <div className="space-y-5">
      <PageHeader title="Donors"
        subtitle="Recurring and trusted donors, worked out from their whole gift history - so the team knows whom to thank, steward or check in with. Names only: look donors up in Raiser's Edge to contact them."
        actions={<>
          <a className="btn-primary" href={dl("xlsx")}><Download size={15} /> Download {seg === "all" ? "all" : GROUP[seg].label.toLowerCase()} (Excel)</a>
          <a className="btn-outline" href={dl("csv")}>CSV</a>
        </>} />
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {(Object.keys(GROUP) as G[]).map((k) => {
          const g = GROUP[k];
          return (
            <button key={k} onClick={() => setSeg(k)} className={`card p-4 text-left transition hover:shadow-md ${seg === k ? "ring-2 ring-brand/40" : ""}`} style={{ borderLeft: `5px solid ${g.color}` }}>
              <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide" style={{ color: g.color }}>{g.label}<g.icon size={16} /></div>
              <div className="num mt-1 text-3xl font-semibold">{fmtInt(data.counts[k])}</div>
              <div className="text-xs text-ink2">{g.text}</div>
            </button>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Seg value={seg as any} onChange={(v) => setSeg(v as any)} options={[...(Object.keys(GROUP) as G[]).map((k) => ({ value: k, label: GROUP[k].label, count: data.counts[k] })), { value: "all", label: "Everyone", count: data.total }]} />
        <input className="input w-64" placeholder="Search a donor" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-sm text-muted">{fmtInt(rows.length)} shown</span>
      </div>
      <div className="card overflow-hidden">
        {rows.length === 0 ? <div className="p-6"><Empty title="No donors here">{seg === "trusted" ? "Trusted donors appear once someone has given in at least two different months and every gift reconciled cleanly." : "Nothing matches."}</Empty></div> : (
          <div className="max-h-[calc(100vh-380px)] overflow-auto">
            <table className="w-full">
              <thead><tr><th className="th">Donor</th><th className="th text-right">Gifts</th><th className="th text-right">Months</th><th className="th text-right">Total (CAD)</th>
                <th className="th">Usually gives by</th><th className="th">Last gift</th><th className="th">Why reach out</th></tr></thead>
              <tbody>{rows.slice(0, 500).map((d: any) => {
                const g = GROUP[d.segment as G];
                return (
                  <tr key={d.donor}>
                    <td className="td"><div className="flex items-center gap-2"><span className="font-medium">{d.donor}</span>
                      <span className="rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: g.color + "1a", color: g.color }}>{g.label}</span></div></td>
                    <td className="td num text-right">{d.gifts}</td>
                    <td className="td num text-right">{d.months}</td>
                    <td className="td num text-right">{fmtMoney(d.total_cad)}{Object.keys(d.other_currency || {}).length > 0 && <div className="text-[11px] text-muted">+ {Object.entries(d.other_currency).map(([c, v]: any) => fmtMoney(v, c)).join(", ")}</div>}</td>
                    <td className="td text-sm"><ChannelBadge channel={d.usual_channel} />{d.usual_currency !== "CAD" ? <span className="ml-1 text-xs text-muted">{d.usual_currency}</span> : null}</td>
                    <td className="td num whitespace-nowrap text-sm">{d.last_gift}</td>
                    <td className="td text-xs text-ink2">{d.reach_out}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
