import { useState } from "react";
import { Link } from "react-router-dom";
import { BrainCircuit, CheckCircle2, FileUp, Play, RotateCcw, ShieldAlert, ShieldCheck, Sparkles, UserCheck, XCircle } from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import { Card, Empty, PageHeader, Seg, Spinner } from "../components/ui";
import { itemName } from "../theme";

// Plain-language audit trail: one sentence per event, newest first. The hash chain is still verified;
// the hashes themselves only show in Detailed view.
const FILTERS = [["", "Everything"], ["review", "Decisions"], ["ruleset,proposal", "Rules"], ["import,run,schedule", "Files & runs"]] as const;

export default function Audit() {
  const [ev, setEv] = useState("");
  const { simple } = useApp();
  const { data } = useFetch<any>(`/api/audit?${api.qs({ limit: 1000 })}`);
  const want = ev ? ev.split(",") : null;
  const items = (data?.items || []).filter((a: any) => (!want || want.some((w) => a.event.startsWith(w))) && !HIDDEN.has(a.event));
  const days: [string, any[]][] = [];
  for (const a of items) {
    const d = new Date(a.at).toLocaleDateString("en-CA", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
    if (!days.length || days[days.length - 1][0] !== d) days.push([d, []]);
    days[days.length - 1][1].push(a);
  }
  return (
    <div className="space-y-4">
      <PageHeader title="Audit trail" subtitle="Everything that happened - who, when and why - newest first. Entries can never be edited or removed." />
      <div className="flex flex-wrap items-center gap-3">
        <Seg value={ev as any} onChange={setEv} options={FILTERS.map(([v, l]) => ({ value: v as any, label: l }))} />
        {data && (data.verify.ok
          ? <span className="flex items-center gap-1.5 rounded-full bg-[#0ca30c]/10 px-3 py-1 text-xs font-medium text-[#086b08]"><ShieldCheck size={14} /> Tamper-proof: all {data.verify.entries.toLocaleString()} entries verified</span>
          : <span className="flex items-center gap-1.5 rounded-full bg-[#d03b3b]/10 px-3 py-1 text-xs font-medium text-[#a32626]"><ShieldAlert size={14} /> Integrity check failed at entry #{data.verify.broken_at}</span>)}
      </div>
      {!data ? <Spinner /> : days.length === 0 ? <Empty title="Nothing yet" /> : days.map(([day, rows]) => (
        <Card key={day} title={day} pad={false}>
          <ul className="divide-y divide-line">
            {rows.map((a: any) => <Entry key={a.id} a={a} simple={simple} />)}
          </ul>
        </Card>
      ))}
    </div>
  );
}

const HIDDEN = new Set(["run.adhoc", "run.scheduled", "run.upload", "run.manual", "run.started"]);  // the "completed" entry says it all

function Entry({ a, simple }: { a: any; simple: boolean }) {
  const { statuses } = useApp();
  const { icon: I, color, text } = describe(a, (s: string) => statuses[s]?.label || s);
  const ref = a.entity?.startsWith("case:") ? a.entity.slice(5) : null;
  return (
    <li className="flex items-start gap-3 px-4 py-2.5">
      <I size={16} className="mt-0.5 shrink-0" style={{ color }} />
      <div className="min-w-0 flex-1 text-sm">
        {text}
        {ref && <Link className="ml-1.5 text-xs text-brand hover:underline" to={`/queue?q=${encodeURIComponent(ref)}&state=`}>open</Link>}
        {!simple && <span className="ml-2 font-mono text-[10px] text-muted">{a.hash.slice(0, 10)}</span>}
      </div>
      <div className="shrink-0 text-right text-xs text-ink2">
        <div>{new Date(a.at).toLocaleTimeString("en-CA", { hour: "2-digit", minute: "2-digit" })}</div>
        <div className="text-muted">{a.actor}</div>
      </div>
    </li>
  );
}

function describe(a: any, label: (s: string) => string): { icon: any; color: string; text: any } {
  const d = a.detail || {};
  const item = a.entity?.startsWith("case:") ? <b className="font-mono text-xs">{itemName(a.entity.slice(5))}</b> : null;
  const why = d.reason ? <span className="text-ink2"> - “{d.reason}”</span> : null;
  const taught = d.teach ? <span className="ml-1 rounded bg-[#6250d6]/10 px-1.5 text-[11px] text-[#6250d6]">taught a rule</span> : null;
  switch (a.event) {
    case "review.accept":
      return { icon: CheckCircle2, color: "#0ca30c", text: <>{d.basis === "bulk" ? "Approved in one click" : "Confirmed"} {item} as {label(d.to)}{why}{taught}</> };
    case "review.correct":
      return { icon: UserCheck, color: "#006bd9", text: <>Corrected {item}: {label(d.from)} → {label(d.to)}{why}{taught}</> };
    case "review.reject":
      return { icon: XCircle, color: "#c98500", text: <>Sent {item} back for investigation{why}</> };
    case "ruleset.activated":
      return { icon: BrainCircuit, color: "#6250d6", text: <>Rules updated ({a.entity}): <b>{d.title || d.note}</b></> };
    case "ruleset.rollback":
      return { icon: RotateCcw, color: "#6250d6", text: <>Rules restored to v{d.to}{d.note ? ` - ${d.note}` : ""}</> };
    case "ruleset.created":
      return { icon: BrainCircuit, color: "#6250d6", text: <>Rules set up ({a.entity})</> };
    case "proposal.created":
      return { icon: Sparkles, color: "#6250d6", text: <>Rule learned: <b>{d.title}</b></> };
    case "proposal.rejected":
      return { icon: XCircle, color: "#8a8985", text: <>Rule change rejected{d.note ? ` - ${d.note}` : ""}</> };
    case "import.rows":
      return { icon: FileUp, color: "#2a78d6", text: <>Imported <b>{a.entity}</b>{d.sheet && d.sheet !== a.entity ? ` (${d.sheet})` : ""}: {d.new} new row{d.new === 1 ? "" : "s"}{d.already_seen ? `, ${d.already_seen} already imported` : ""}{d.updated ? `, ${d.updated} corrected` : ""}</> };
    case "run.completed":
      return { icon: Play, color: "#2a78d6", text: <>Reconciled {d.cases?.toLocaleString() ?? ""} items{d.new_exceptions ? ` - ${d.new_exceptions} new to look at` : ""}{d.resolved ? `, ${d.resolved} resolved` : ""}</> };
    case "ai.advice":
      return { icon: Sparkles, color: "#6250d6", text: <>AI suggested {label(d.suggested_status)} for {item}</> };
    case "settings.ai":
      return { icon: Sparkles, color: "#6250d6", text: <>AI helper set to {d.provider}</> };
    case "inbox.failed":
      return { icon: ShieldAlert, color: "#d03b3b", text: <>Could not import <b>{a.entity}</b>: {d.error}</> };
    case "schedule.ran":
      return { icon: Play, color: "#2a78d6", text: <>Scheduled run started{d.schedule ? ` - ${d.schedule}` : ""}</> };
    case "workspace.created":
      return { icon: Play, color: "#8a8985", text: <>Workspace created</> };
    default:
      return { icon: Play, color: "#8a8985", text: <>{a.event.replace(/[._]/g, " ")} {a.entity && <span className="font-mono text-xs text-ink2">{a.entity}</span>}</> };
  }
}
