import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, Shuffle, Users } from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import { Card, PageHeader, Spinner } from "../components/ui";
import { fmtMoney } from "../theme";

export default function Team() {
  const { user, users, toast, refresh } = useApp();
  const { data, reload } = useFetch<any>("/api/team");
  const nav = useNavigate();
  const [people, setPeople] = useState<string[]>([]);
  // Pre-tick the associates once the user list arrives, so "Share out now" works straight away.
  useEffect(() => { if (users.length && !people.length) setPeople(users.filter((u) => u.role === "reviewer").map((u) => u.name)); }, [users.length]);
  const [scope, setScope] = useState("exception");
  const [strategy, setStrategy] = useState("balanced");
  const [busy, setBusy] = useState(false);
  const [plan, setPlan] = useState<any>(null);
  if (!data) return <Spinner />;
  const isMgr = user?.role === "approver";
  const share = async () => {
    setBusy(true);
    try {
      const r = await api.post("/api/assign/auto", { by: user?.name, people, scope, strategy });
      setPlan(r.plan);
      toast(`${r.assigned} item(s) shared out`);
      reload(); refresh();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const maxP = Math.max(1, ...data.people.map((p: any) => p.pending));
  return (
    <div className="space-y-5">
      <PageHeader title="Team & assignments"
        subtitle="Everyone sees everything; each person works their own list (Review queue → Mine). Managers share out the work; associates can also take unassigned items." />
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
        {data.people.map((p: any) => (
          <button key={p.name} onClick={() => nav(`/queue?assignee=${encodeURIComponent(p.name)}&state=pending`)} className="card p-4 text-left transition hover:border-brand/40 hover:shadow-md">
            <div className="flex items-center gap-3">
              <div className="grid h-10 w-10 place-items-center rounded-full bg-brand text-sm font-semibold text-white">{p.name.split(" ").map((x: string) => x[0]).join("")}</div>
              <div><div className="font-semibold">{p.name}</div><div className="text-xs text-ink2">{p.title}</div></div>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-1 text-center">
              <div><div className="num text-lg font-semibold">{p.pending}</div><div className="text-[10px] text-muted">to do</div></div>
              <div><div className="num text-lg font-semibold text-[#a32626]">{p.pending_exceptions}</div><div className="text-[10px] text-muted">exceptions</div></div>
              <div><div className="num text-lg font-semibold text-[#086b08]">{p.decided_today}</div><div className="text-[10px] text-muted">done today</div></div>
            </div>
            <div className="mt-3 h-1.5 rounded-full bg-black/[.06]"><div className="h-full rounded-full bg-brand" style={{ width: `${(p.pending / maxP) * 100}%` }} /></div>
            <div className="mt-1 text-[11px] text-muted">{fmtMoney(p.pending_cad, "CAD", 0)} to review{p.avg_seconds ? ` · ~${Math.round(p.avg_seconds)}s per decision` : ""}</div>
          </button>
        ))}
      </div>
      <Card title={<span className="flex items-center gap-2"><Shuffle size={16} /> Share out the work</span>}
        subtitle={`${data.unassigned_pending} items need a person and are not assigned yet. Already-assigned items are left alone.`}>
        {!isMgr ? (
          <p className="text-sm text-ink2">Only a Finance Manager or Director can share out work. You can take items yourself from the Review queue (select → "Take them").</p>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div>
              <div className="label mb-1">Who</div>
              {users.map((u) => (
                <label key={u.name} className="flex items-center gap-2 py-0.5 text-sm">
                  <input type="checkbox" checked={people.includes(u.name)} onChange={(e) => setPeople(e.target.checked ? [...people, u.name] : people.filter((x) => x !== u.name))} />
                  {u.name} <span className="text-xs text-muted">{u.title}</span>
                </label>
              ))}
            </div>
            <div className="space-y-3">
              <div><div className="label mb-1">What</div>
                <select className="input w-full" value={scope} onChange={(e) => setScope(e.target.value)}>
                  <option value="exception">Exceptions</option><option value="signoff">Sign-offs</option><option value="all">Exceptions and sign-offs</option>
                </select></div>
              <div><div className="label mb-1">How</div>
                <select className="input w-full" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                  <option value="balanced">Balanced - equal share each, big items spread out</option>
                  <option value="by_type">By type - each person gets the same kinds of problem</option>
                </select></div>
              <button className="btn-primary" onClick={share} disabled={busy || !people.length}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Users size={14} />} Share out now</button>
              {!people.length && <div className="mt-1 text-xs text-[#9a3d14]">Tick at least one person on the left.</div>}
            </div>
            <div className="rounded-lg bg-surface p-3 text-xs">
              <div className="label mb-1">Result</div>
              {plan ? Object.entries(plan).map(([p, v]: any) => <div key={p} className="flex justify-between py-0.5"><span>{p}</span><span className="num">{v.items} items · {fmtMoney(v.cad, "", 0)}</span></div>)
                : <span className="text-ink2">Balanced hands out the largest items first, each to whoever has the fewest so far - so counts are even and big items are spread. Assignments carry over to the next runs.</span>}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
