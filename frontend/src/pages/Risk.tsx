import { useNavigate } from "react-router-dom";
import { ArrowRight, ShieldAlert, ShieldCheck } from "lucide-react";
import { useFetch } from "../store";
import Chart, { axisCommon } from "../components/Chart";
import { Card, Money, PageHeader, Spinner } from "../components/ui";
import { STATUS_COLOR, fmtMoney, itemName } from "../theme";

// Risk & fraud, built around three questions: is anything wrong, what does it look like, what do I do?
const SEV = { high: { color: STATUS_COLOR.critical, label: "Act now" }, medium: { color: "#c98500", label: "Worth a look" } } as const;

export default function Risk() {
  const { data } = useFetch<any>("/api/risk");
  const nav = useNavigate();
  if (!data) return <Spinner />;
  const signals = (data.signals || []).filter((g: any) => g.count > 0);
  const open = signals.filter((g: any) => g.pending > 0);
  const pendingItems = (data.items || []).filter((i: any) => i.review_state === "pending" || i.review_state === "rejected");
  const flaggedDays = (data.daily || []).filter((d: any) => d.flagged > 0).length;
  return (
    <div className="space-y-5">
      <PageHeader title="Risk & fraud" subtitle="Patterns that can mean fraud or a mistake - each one says what it looks like and what to do. Flagged items are never approved in one click." />

      {open.length === 0 ? (
        <div className="card flex items-center gap-4 p-5" style={{ borderLeft: `5px solid ${STATUS_COLOR.good}` }}>
          <ShieldCheck size={30} style={{ color: STATUS_COLOR.good }} />
          <div><div className="text-lg font-semibold">All clear</div><div className="text-sm text-ink2">No open fraud or error patterns in this period{signals.length ? " - everything flagged has been reviewed" : ""}.</div></div>
        </div>
      ) : (
        <div className="card flex flex-wrap items-center gap-4 p-5" style={{ borderLeft: `5px solid ${STATUS_COLOR.critical}` }}>
          <ShieldAlert size={30} style={{ color: STATUS_COLOR.critical }} />
          <div className="flex-1">
            <div className="text-lg font-semibold">{pendingItems.length} item{pendingItems.length === 1 ? "" : "s"} to look at, in {open.length} pattern{open.length === 1 ? "" : "s"}</div>
            <div className="text-sm text-ink2">{fmtMoney(pendingItems.reduce((a: number, i: any) => a + (i.amount_cad || 0), 0), "CAD", 0)} involved{flaggedDays ? ` · flagged on ${flaggedDays} day(s)` : ""}</div>
          </div>
          {pendingItems[0] && <button className="btn-primary" onClick={() => nav(`/case/${pendingItems[0].case_id}`)}>Start with the riskiest <ArrowRight size={15} /></button>}
        </div>
      )}

      {signals.length > 0 && (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 xl:grid-cols-3">
          {signals.map((g: any) => {
            const sev = (SEV as any)[g.severity] || SEV.medium;
            return (
              <div key={g.code} className="card flex flex-col p-4" style={{ borderTop: `4px solid ${sev.color}` }}>
                <div className="flex items-center justify-between">
                  <span className="rounded-full px-2 py-0.5 text-[11px] font-semibold" style={{ background: sev.color + "1a", color: sev.color }}>{g.pending ? sev.label : "Reviewed"}</span>
                  <span className="num text-2xl font-semibold">{g.count}</span>
                </div>
                <div className="mt-2 font-semibold">{g.label}</div>
                <div className="mt-1 text-sm text-ink2"><b className="text-ink">Looks like:</b> {g.explain}</div>
                {g.todo && <div className="mt-1 text-sm text-ink2"><b className="text-ink">What to do:</b> {g.todo}</div>}
                <div className="mt-auto flex items-center justify-between pt-3 text-xs text-muted">
                  <span>{fmtMoney(g.amount_cad, "CAD", 0)} · {g.pending} open</span>
                  <button className="font-medium text-brand hover:underline" onClick={() => nav(`/queue?flag=${g.code}&state=`)}>See the items →</button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {pendingItems.length > 0 && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
          <Card className="xl:col-span-3" title="Look at these first" subtitle="Riskiest first." pad={false}>
            <ul className="divide-y divide-line">
              {pendingItems.slice(0, 12).map((i: any) => (
                <li key={i.case_id} className="flex cursor-pointer items-center gap-3 px-4 py-2.5 hover:bg-surface" onClick={() => nav(`/case/${i.case_id}`)}>
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: i.score >= 3 ? STATUS_COLOR.critical : "#c98500" }} />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium">{i.signals.join(" · ")}</div>
                    <div className="text-xs text-muted">{itemName(i.item)} · {i.donor || "unknown donor"} · {i.date}</div>
                  </div>
                  <Money v={i.amount_cad} />
                  <ArrowRight size={14} className="text-muted" />
                </li>
              ))}
            </ul>
          </Card>
          <Card className="xl:col-span-2" title="When it happened" subtitle="Flagged gifts per day - a sudden spike is the thing to notice.">
            <Chart height={260} option={{
              grid: { left: 8, right: 8, top: 10, bottom: 8, containLabel: true },
              tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
              xAxis: { type: "category", data: data.daily.map((d: any) => d.date.slice(5)), ...axisCommon, splitLine: { show: false } },
              yAxis: { type: "value", minInterval: 1, ...axisCommon },
              series: [{ name: "Flagged gifts", type: "bar", data: data.daily.map((d: any) => d.flagged), itemStyle: { color: STATUS_COLOR.critical, borderRadius: [3, 3, 0, 0] }, barWidth: "60%" }],
            }} />
          </Card>
        </div>
      )}
    </div>
  );
}
