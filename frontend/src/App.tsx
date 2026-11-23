import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  BrainCircuit, ChevronDown, Clapperboard, Database, FileText, Home, ListChecks, Loader2, Play, Plus,
  Compass, HeartHandshake, Monitor, Moon, Presentation, ShieldAlert, ShieldCheck, Sun, Upload, Users, Workflow, X,
} from "lucide-react";
import { useIsDark, useMode } from "./theme-mode";
import Toasts from "./components/Toasts";
import { api } from "./api";
import { useApp, useFetch } from "./store";
import Overview from "./pages/Overview";
import Queue from "./pages/Queue";
import CaseView from "./pages/CaseView";
import Records from "./pages/Records";
import Rules from "./pages/Rules";
import Summary from "./pages/Summary";
import Audit from "./pages/Audit";
import HowItWorks from "./pages/HowItWorks";
import Team from "./pages/Team";
import Diagrams, { DiagramCapture } from "./pages/Diagrams";
import FilesRuns from "./pages/FilesRuns";
import Risk from "./pages/Risk";
import Donors from "./pages/Donors";
import Present from "./pages/Present";
import Tour from "./components/Tour";

function TeamOrHome() {
  const { solo } = useApp();
  return solo ? <Navigate to="/" replace /> : <Team />;
}

export default function App() {
  const loc = useLocation();
  if (new URLSearchParams(loc.search).get("capture")) return <DiagramCapture />;
  if (loc.pathname === "/present") return <><Present /><Toasts /></>;
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-y-auto px-6 py-5">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/queue" element={<Queue />} />
            <Route path="/case/:id" element={<CaseView />} />
            <Route path="/team" element={<TeamOrHome />} />
            <Route path="/schedules" element={<Navigate to="/data#schedules" replace />} />
            <Route path="/records" element={<Records />} />
            <Route path="/rules" element={<Rules />} />
            <Route path="/accuracy" element={<Navigate to="/" replace />} />
            <Route path="/summary" element={<Summary />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/economics" element={<Navigate to="/" replace />} />
            <Route path="/data" element={<FilesRuns />} />
            <Route path="/how" element={<HowItWorks />} />
            <Route path="/diagrams" element={<Diagrams />} />
            <Route path="/close" element={<Navigate to="/" replace />} />
            <Route path="/risk" element={<Risk />} />
            <Route path="/donors" element={<Donors />} />
          </Routes>
        </main>
      </div>
      <Toasts />
      <Tour />
    </div>
  );
}

function Sidebar() {
  const { simple, user, solo } = useApp();
  const dark = useIsDark();
  const { data: ov } = useFetch<any>("/api/overview");
  const { data: wl } = useFetch<any>(user ? `/api/workload?user=${encodeURIComponent(user.name)}` : null, [user?.name]);
  const groups: { title: string; items: { to: string; label: string; icon: any; badge?: number; detailed?: boolean }[] }[] = [
    { title: "", items: [{ to: "/", label: "Today", icon: Home }] },
    { title: "Work", items: [
      { to: "/queue", label: "Review queue", icon: ListChecks, badge: wl?.mine ? (solo ? wl.team.exception + wl.team.signoff : wl.mine.exception + wl.mine.signoff) : undefined },
      { to: "/data", label: "Files & runs", icon: Upload, badge: ov?.inbox_waiting },
      { to: "/risk", label: "Risk & fraud", icon: ShieldAlert, badge: ov?.risk_pending },
      { to: "/donors", label: "Donors", icon: HeartHandshake },
      ...(solo ? [] : [{ to: "/team", label: "Team & assignments", icon: Users }]),
    ] },
    { title: "Results", items: [
      { to: "/summary", label: "Audit report", icon: FileText },
      { to: "/records", label: "All records", icon: Database },
    ] },
    { title: "Control", items: [
      { to: "/rules", label: "Rules & learning", icon: BrainCircuit, badge: ov?.open_proposals },
      { to: "/audit", label: "Audit trail", icon: ShieldCheck },
    ] },
    { title: "Learn", items: [
      { to: "/present", label: "Presentation", icon: Presentation },
      { to: "/diagrams", label: "See it in motion", icon: Clapperboard },
      { to: "/how", label: "How it works", icon: Workflow },
    ] },
  ];
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-line bg-card">
      <div className="px-5 pb-3 pt-5">
        <img src={dark ? "/brand/wateraid-logo-white.png" : "/brand/wateraid-logo.png"} alt="WaterAid" className="h-8" />
        <div className="mt-2 text-[11px] font-semibold uppercase tracking-wide text-muted">Canada · Reconciliation Assistant</div>
      </div>
      <nav className="flex-1 space-y-3 overflow-y-auto px-3 py-2">
        {groups.map((g) => (
          <div key={g.title || "home"}>
            {g.title && <div className="mb-1 px-3 text-[10px] font-semibold uppercase tracking-wider text-muted">{g.title}</div>}
            {g.items.filter((it) => !(simple && it.detailed)).map((it) => (
              <NavLink key={it.to} to={it.to} end={it.to === "/"} data-tour={`nav-${it.to}`}
                className={({ isActive }) => `flex items-center gap-2.5 rounded-lg px-3 py-1.5 text-sm transition ${isActive ? "bg-brand/10 font-semibold text-brand-dark" : "text-ink2 hover:bg-black/5"}`}>
                <it.icon size={16} />
                <span className="flex-1">{it.label}</span>
                {!!it.badge && <span className="num rounded-full bg-ink px-1.5 text-[11px] font-semibold text-white">{it.badge}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="m-3 rounded-lg bg-brand/[.06] p-3 text-[11px] leading-relaxed text-ink2">
        The assistant <b>suggests</b>; people <b>decide</b>. Every decision is logged with who, when and why.
      </div>
    </aside>
  );
}

function TopBar() {
  const { ws, setWs, user, users, setUser, refresh, toast, simple, setSimple } = useApp();
  const { data: wss, reload } = useFetch<any[]>("/api/workspaces");
  const { data: ov } = useFetch<any>("/api/overview");
  const [running, setRunning] = useState(false);
  const [creating, setCreating] = useState(false);
  const [menu, setMenu] = useState(false);
  const [mode, setMode] = useMode();
  const nav = useNavigate();
  const run = async (importInbox: boolean) => {
    setMenu(false);
    setRunning(true);
    try {
      const r = await api.post("/api/runs", { actor: user?.name, import_inbox: importInbox });
      const files = (r.imported || []).length;
      toast(`Done${files ? ` - ${files} file(s) imported` : ""}: ${r.digest.new_exceptions} new to look at, ${r.digest.resolved} resolved since last run`);
      refresh();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setRunning(false);
    }
  };
  useEffect(() => { reload(); }, [ws]);
  return (
    <header className="flex items-center gap-3 border-b border-line bg-card px-6 py-2.5">
      <select className="input py-1" value={ws} onChange={(e) => { setWs(e.target.value); nav("/"); }} title="Workspace (e.g. one per entity or year)">
        {(wss || [{ name: ws }]).map((w) => <option key={w.name} value={w.name}>{w.name}{w.gifts ? ` · ${w.gifts.toLocaleString()} gifts` : ""}</option>)}
      </select>
      <button className="btn-ghost px-2 text-xs" title="Start a new, separate workspace (e.g. for practice files)" onClick={() => setCreating(true)}><Plus size={15} /><span className="hidden lg:inline">New</span></button>
      {ov?.run && (
        <div className="hidden items-center gap-2 text-xs text-ink2 xl:flex">
          <span className="whitespace-nowrap rounded bg-surface px-2 py-1 ring-1 ring-line">Bank data up to <b>{ov.run.as_of || ov.run.period_end}</b></span>
          {ov.next_schedule && <span className="hidden whitespace-nowrap rounded bg-surface px-2 py-1 ring-1 ring-line 2xl:inline">Next auto-run {new Date(ov.next_schedule.next_run_at).toLocaleString("en-CA", { weekday: "short", hour: "2-digit", minute: "2-digit" })}</span>}
        </div>
      )}
      <div className="flex-1" />
      <div className="flex rounded-lg border border-line p-0.5" title="Light / dark / follow my computer">
        {([["light", Sun], ["dark", Moon], ["system", Monitor]] as const).map(([m, I]) => (
          <button key={m} aria-label={`${m} theme`} onClick={() => setMode(m)} className={`rounded-md px-1.5 py-1 ${mode === m ? "bg-ink text-white" : "text-ink2"}`}><I size={14} /></button>
        ))}
      </div>
      <button className="btn-ghost text-xs" onClick={() => window.dispatchEvent(new Event("start-tour"))} title="A 1-minute guided tour"><Compass size={15} /> Tour</button>
      <div className="relative">
        <div className="flex">
          <button data-tour="run" className="btn-primary whitespace-nowrap rounded-r-none" onClick={() => run(true)} disabled={running} title="Pick up any files waiting in the inbox, then reconcile">
            {running ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />} Run now
          </button>
          <button className="btn-primary rounded-l-none border-l border-white/30 px-1.5" onClick={() => setMenu(!menu)} disabled={running}><ChevronDown size={15} /></button>
        </div>
        {menu && (
          <div className="absolute right-0 z-30 mt-1 w-64 rounded-lg border border-line bg-card p-1 text-sm shadow-lg">
            <button className="w-full rounded-md px-3 py-2 text-left hover:bg-surface" onClick={() => run(true)}><b>Import inbox & reconcile</b><div className="text-xs text-ink2">Same as the daily run</div></button>
            <button className="w-full rounded-md px-3 py-2 text-left hover:bg-surface" onClick={() => run(false)}><b>Reconcile only</b><div className="text-xs text-ink2">Re-check what is already loaded</div></button>
            <button className="w-full rounded-md px-3 py-2 text-left hover:bg-surface" onClick={() => { setMenu(false); nav("/data#schedules"); }}><b>Schedules…</b><div className="text-xs text-ink2">Change when it runs automatically</div></button>
          </div>
        )}
      </div>
      <div className="flex items-center gap-2 border-l border-line pl-3">
        <div className="grid h-8 w-8 place-items-center rounded-full bg-brand text-xs font-semibold text-white">
          {user?.name.split(" ").map((x) => x[0]).join("")}
        </div>
        <div className="leading-tight">
          {users.length > 1 ? (
            <select className="bg-transparent text-sm font-medium outline-none" value={user?.name} onChange={(e) => setUser(users.find((u) => u.name === e.target.value)!)}>
              {users.map((u) => <option key={u.name}>{u.name}</option>)}
            </select>
          ) : <div className="text-sm font-medium">{user?.name}</div>}
          <div className="whitespace-nowrap text-[11px] text-muted">{user?.title}</div>
        </div>
      </div>
      {creating && <NewWorkspace onClose={() => setCreating(false)} onDone={(n) => { setCreating(false); reload(); setWs(n); nav("/"); }} />}
    </header>
  );
}

function NewWorkspace({ onClose, onDone }: { onClose: () => void; onDone: (n: string) => void }) {
  const { toast } = useApp();
  const [name, setName] = useState("synthetic-2");
  const [seed, setSeed] = useState("synthetic");
  const [size, setSize] = useState(3000);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try {
      await api.post("/api/workspaces", { name, seed, size });
      toast(`Workspace '${name}' ready`);
      onDone(name);
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/30" onClick={onClose}>
      <div className="card w-[440px] p-5" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="font-semibold">New workspace</h3>
          <button className="btn-ghost px-1" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="space-y-3">
          <label className="block"><span className="label">Name</span><input className="input mt-1 w-full" value={name} onChange={(e) => setName(e.target.value)} /></label>
          <div>
            <span className="label">Start with</span>
            <div className="mt-1 grid grid-cols-3 gap-2">
              {[["sample", "Sample (A1)"], ["synthetic", "Synthetic month"], ["empty", "Empty"]].map(([v, l]) => (
                <button key={v} onClick={() => setSeed(v)} className={`rounded-lg border px-2 py-2 text-sm ${seed === v ? "border-brand bg-brand/5 font-semibold" : "border-line"}`}>{l}</button>
              ))}
            </div>
          </div>
          {seed === "synthetic" && (
            <label className="block"><span className="label">Gifts in the month</span>
              <input type="range" min={500} max={25000} step={500} value={size} onChange={(e) => setSize(+e.target.value)} className="mt-2 w-full" />
              <div className="num text-sm">{size.toLocaleString()} gifts · CAD plus USD/GBP/EUR/AUD edge cases · Stripe, CanadaHelps, PAD, cheque, e-transfer</div>
            </label>
          )}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button className="btn-outline" onClick={onClose}>Cancel</button>
          <button className="btn-primary" onClick={go} disabled={busy}>{busy && <Loader2 size={14} className="animate-spin" />} Create</button>
        </div>
      </div>
    </div>
  );
}
