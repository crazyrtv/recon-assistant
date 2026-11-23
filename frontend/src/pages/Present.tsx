import { ReactNode, useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight, BadgeCheck, Banknote, BookOpenCheck, Bot, BrainCircuit, Building2, CalendarClock, ChevronLeft, ChevronRight, Clock, Database,
  FileSpreadsheet, Gift, HandHeart, HeartHandshake, KeyRound, Landmark, Laptop, Lock, Maximize2, ShieldCheck, Sparkles, Undo2, UserCheck, Users, X,
} from "lucide-react";
import { useFetch } from "../store";
import Motion, { duration } from "../components/Motion";
import { FLOW } from "./Diagrams";

// Five-minute story for the judges, one rubric criterion per slide. Live numbers come from the open workspace;
// cost and time figures are the team's business case (WaterAid_Donation_Reconciliation_Solution_Business_Case.pptx).
const BIZ = {   // from imp_ppt.pptx (WaterAid Canada impact targets, CAD before tax, 500 transactions / month)
  txPerMonth: 500, txPerYear: 6000, hoursToday: 800, hoursTarget: 255, released: 545, fte: 0.3, rate: 36.67, value: 20000, net: 19000,
  run: 1000, perTx: 0.17, fiveYear: 5526, fiveYearByYear: [1000, 1050, 1103, 1158, 1216],
  budget: [["Maintenance (5 h × C$75)", 375], ["Cloud server", 240], ["Backups & storage", 120], ["AI allowance (C$10 / month)", 120], ["Recovery (1 h × C$75)", 75], ["Contingency", 70]] as [string, number][],
  routes: [
    { name: "Routine", share: "70%", count: 350, min: [5, 0.5], hours: ["29h 10m", "2h 55m"], h: [29.17, 2.92], saved: "26h 15m", how: "30-second quick review" },
    { name: "High value", share: "10%", count: 50, min: [5, 2], hours: ["4h 10m", "1h 40m"], h: [4.17, 1.67], saved: "2h 30m", how: "2-minute individual sign-off" },
    { name: "Exceptions", share: "20%", count: 100, min: [20, 10], hours: ["33h 20m", "16h 40m"], h: [33.33, 16.67], saved: "16h 40m", how: "10 minutes with evidence and AI help" },
  ],
};

export default function Present() {
  const nav = useNavigate();
  const { data: ov } = useFetch<any>("/api/overview");
  const { data: donors } = useFetch<any>("/api/donors");
  const { data: risk } = useFetch<any>("/api/risk");
  const [i, setI] = useState(0);
  const slides = buildSlides(ov, donors, risk);
  const go = useCallback((d: number) => setI((x) => Math.max(0, Math.min(slides.length - 1, x + d))), [slides.length]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (["ArrowRight", " ", "PageDown"].includes(e.key)) go(1);
      else if (["ArrowLeft", "PageUp"].includes(e.key)) go(-1);
      else if (e.key === "Escape") nav("/");
      else if (e.key.toLowerCase() === "f") document.documentElement.requestFullscreen?.();
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [go, nav]);
  const s = slides[i];
  return (
    <div className="fixed inset-0 overflow-hidden bg-[#071a33] text-white">
      <div className="pointer-events-none absolute -right-40 -top-40 h-[620px] w-[620px] rounded-full bg-[#1f6fd1]/30 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-52 -left-40 h-[560px] w-[560px] rounded-full bg-[#00a0e1]/20 blur-3xl" />
      <div className="relative flex h-full flex-col px-14 py-9">
        <div className="flex items-center gap-4">
          <img src="/brand/wateraid-logo-white.png" alt="WaterAid" className="h-8" />
          <div className="text-xs uppercase tracking-[.2em] text-white/50">Donation Reconciliation Assistant</div>
          <div className="flex-1" />
          {s.rubric && <div className="rounded-full bg-white/10 px-4 py-1.5 text-sm font-medium ring-1 ring-white/20">{s.rubric}</div>}
          <button className="rounded-full p-2 text-white/60 hover:bg-white/10" onClick={() => document.documentElement.requestFullscreen?.()} aria-label="Full screen"><Maximize2 size={18} /></button>
          <button className="rounded-full p-2 text-white/60 hover:bg-white/10" onClick={() => nav("/")} aria-label="Close"><X size={18} /></button>
        </div>
        <div key={i} className="toast-in flex flex-1 flex-col justify-center">{s.body}</div>
        <div className="flex items-center gap-3">
          <button className="rounded-full p-2 hover:bg-white/10 disabled:opacity-30" disabled={i === 0} onClick={() => go(-1)} aria-label="Previous"><ChevronLeft /></button>
          <div className="flex gap-1.5">{slides.map((_, k) => <button key={k} onClick={() => setI(k)} className={`h-2 rounded-full transition-all ${k === i ? "w-8 bg-[#3b9cff]" : "w-2 bg-white/30"}`} aria-label={`Slide ${k + 1}`} />)}</div>
          <button className="rounded-full p-2 hover:bg-white/10 disabled:opacity-30" disabled={i === slides.length - 1} onClick={() => go(1)} aria-label="Next"><ChevronRight /></button>
          <div className="flex-1" />
          <div className="text-xs text-white/40">← → to move · F full screen · Esc to leave</div>
        </div>
      </div>
    </div>
  );
}

const Big = ({ v, l, c = "#3b9cff" }: { v: ReactNode; l: ReactNode; c?: string }) => (
  <div><div className="text-6xl font-bold leading-none tracking-tight" style={{ color: c }}>{v}</div><div className="mt-2 text-lg text-white/70">{l}</div></div>
);
const Tile = ({ icon: I, t, d, c = "#3b9cff" }: { icon: any; t: ReactNode; d: ReactNode; c?: string }) => (
  <div className="rounded-2xl bg-white/[.07] p-5 ring-1 ring-white/10">
    <div className="grid h-11 w-11 place-items-center rounded-xl" style={{ background: c + "33", color: c }}><I size={22} /></div>
    <div className="mt-3 text-xl font-semibold">{t}</div><div className="mt-1 text-[15px] leading-snug text-white/65">{d}</div>
  </div>
);
const H = ({ k, t, sub }: { k: string; t: ReactNode; sub?: ReactNode }) => (
  <div className="mb-8"><div className="text-sm font-semibold uppercase tracking-[.2em] text-[#3b9cff]">{k}</div>
    <div className="mt-2 max-w-5xl text-5xl font-bold leading-tight">{t}</div>{sub && <div className="mt-3 max-w-4xl text-xl text-white/65">{sub}</div>}</div>
);
const cad = (n: number) => `C$${Math.round(n).toLocaleString("en-CA")}`;

// System architecture: real parts, real data flow, and where a person checks the work.
function Architecture() {
  const Box = ({ icon: I, t, d, c = "#3b9cff", human = false }: { icon: any; t: string; d: string; c?: string; human?: boolean }) => (
    <div className={`rounded-xl p-3 ring-1 ${human ? "bg-[#3ddc97]/15 ring-[#3ddc97]/50" : "bg-white/[.07] ring-white/15"}`}>
      <div className="flex items-center gap-2 font-semibold"><I size={18} style={{ color: human ? "#3ddc97" : c }} />{t}</div>
      <div className="mt-0.5 text-[13px] leading-snug text-white/60">{d}</div>
    </div>
  );
  const Col = ({ title, children, w = "" }: { title: string; children: ReactNode; w?: string }) => (
    <div className={`flex flex-col gap-2 ${w}`}><div className="text-xs font-semibold uppercase tracking-[.18em] text-white/45">{title}</div>{children}</div>
  );
  const Arrow = () => <div className="flex items-center self-center"><ArrowRight className="text-white/35" size={26} /></div>;
  return (
    <div>
      <H k="Architecture" t={<>A real system - and <span className="text-[#3ddc97]">a person makes every call that matters.</span></>} />
      <div className="flex items-stretch gap-3">
        <Col title="Sources" w="w-52">
          <Box icon={Gift} t="Donor system" d="Fundraise Up / Raiser's Edge" />
          <Box icon={Banknote} t="Stripe · CanadaHelps" d="charges, fees, payouts" />
          <Box icon={Landmark} t="Bank statement" d="deposits, broker sales" />
          <Box icon={BookOpenCheck} t="General ledger" d="revenue, fees, gains" />
        </Col>
        <Arrow />
        <Col title="Files in" w="w-48">
          <Box icon={FileSpreadsheet} t="OneDrive folder" d="or drag-and-drop upload" />
          <Box icon={CalendarClock} t="Scheduler" d="runs 06:00 daily, or Run now" />
        </Col>
        <Arrow />
        <Col title="Reconciliation server (Python)" w="flex-1">
          <div className="grid grid-cols-2 gap-2">
            <Box icon={Database} t="Importer" d="reads any layout; never counts a row twice" />
            <Box icon={ShieldCheck} t="Rules engine" d="links 4 sources; checks to the cent" />
            <Box icon={BrainCircuit} t="Learner" d="Teach → versioned rule, undoable" />
            <Box icon={Lock} t="Audit trail" d="every action, hash-chained" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Box icon={Database} t="Database" d="SQLite → PostgreSQL, same code" c="#a78bfa" />
            <Box icon={Bot} t="AI service (optional)" d="Claude API or a local Llama - sees one item, only suggests" c="#a78bfa" />
          </div>
        </Col>
        <Arrow />
        <Col title="People & outputs" w="w-56">
          <Box icon={UserCheck} t="Review queue" d="a person decides every problem and $500+ match" human />
          <Box icon={BrainCircuit} t="Teach" d="a person approves each new rule (undo any time)" human />
          <Box icon={FileSpreadsheet} t="Audit report" d="$0 unexplained, signed off" />
          <Box icon={KeyRound} t="Microsoft sign-in" d="Entra ID when hosted" />
        </Col>
      </div>
      <div className="mt-6 flex flex-wrap gap-x-8 gap-y-2 text-[15px] text-white/80">
        {["Exact to the cent - 1¢ goes to a person", "Unreadable values never guessed", "0 false automatic matches on the benchmark trap set", "Every learned rule versioned and undoable"].map((t) => (
          <span key={t} className="flex items-center gap-2"><BadgeCheck size={18} className="text-[#3ddc97]" />{t}</span>))}
      </div>
    </div>
  );
}

function buildSlides(ov: any, _donors: any, _risk: any): { rubric?: string; body: ReactNode }[] {
  const st = ov?.stats;
  const items = st?.cases || 0;
  const auto = st ? ((st.by_status.MATCHED?.count || 0) + (st.by_status.MATCHED_TIMING?.count || 0)) / Math.max(1, items) : 0;
  const maxBudget = Math.max(...BIZ.budget.map((b) => b[1]));
  const maxH = Math.max(...BIZ.routes.map((r) => r.h[0]));
  return [
    { body: <FlowVideo /> },
    { rubric: "Mission Impact", body: (
      <div>
        <H k="Impact targets for WaterAid Canada" t={<>More time for <span className="text-[#3ddc97]">mission-focused work.</span></>} />
        <div className="grid grid-cols-3 gap-6">
          {[[Clock, `${BIZ.released} hours`, "freed each year", "for mission-focused work", "#3ddc97"],
            [BadgeCheck, "68% less", "review time", "attention goes to the exceptions", "#3b9cff"],
            [Banknote, `C$${BIZ.perTx.toFixed(2)}`, "per transaction", "with human approval and traceable decisions", "#ffb547"]].map(([I, v, t, d, c]: any) => (
            <div key={t} className="rounded-3xl bg-white/[.07] p-7 ring-1 ring-white/10" style={{ borderTop: `5px solid ${c}` }}>
              <I size={30} style={{ color: c }} />
              <div className="mt-4 text-7xl font-bold leading-none tracking-tight" style={{ color: c }}>{v}</div>
              <div className="mt-3 text-2xl font-semibold">{t}</div>
              <div className="mt-2 text-base text-white/60">{d}</div>
            </div>))}
        </div>
        <div className="mt-8 flex flex-wrap items-center gap-4">
          <div className="rounded-2xl bg-[#3ddc97]/15 px-6 py-4 text-2xl font-semibold ring-1 ring-[#3ddc97]/40">About <span className="text-[#3ddc97]">{cad(BIZ.net)}</span> in net annual staff capacity value</div>
          {st && <div className="text-base text-white/60">Live in this workspace: {items.toLocaleString()} items checked · {Math.round(auto * 100)}% lined up with no one touching them</div>}
        </div>
        <div className="mt-6 max-w-5xl text-sm text-white/45">Planning targets at {BIZ.txPerMonth} transactions a month. Free build and deployment. Unit cost excludes existing staff time. Capacity value is not payroll savings. Pilot validation is required.</div>
      </div>) },
    { rubric: "Feasibility & Adoption", body: (
      <div>
        <H k="Time savings - and the assumptions behind them" t={<><span className="text-[#ff7a7a]">{BIZ.hoursToday} h</span> a year today → <span className="text-[#3ddc97]">{BIZ.hoursTarget} h</span> with the solution.</>}
          sub={`${BIZ.released} hours released = 68% less review time = ${BIZ.fte} of a role (at 1,800 h a year). ${BIZ.txPerMonth} transactions a month.`} />
        <div className="space-y-5">
          {BIZ.routes.map((r) => (
            <div key={r.name} className="grid grid-cols-[220px_1fr_170px] items-center gap-6">
              <div><div className="text-xl font-semibold">{r.name}</div><div className="text-sm text-white/55">{r.share} · {r.count} a month · {r.how}</div></div>
              <div className="space-y-1.5">
                <div className="flex items-center gap-3"><div className="h-5 rounded-full bg-[#ff7a7a]/80" style={{ width: `${(r.h[0] / maxH) * 100}%` }} /><span className="whitespace-nowrap text-sm text-white/70">today {r.hours[0]} · {r.min[0]} min each</span></div>
                <div className="flex items-center gap-3"><div className="h-5 rounded-full bg-[#3ddc97]" style={{ width: `${Math.max(1.5, (r.h[1] / maxH) * 100)}%` }} /><span className="whitespace-nowrap text-sm text-white/70">target {r.hours[1]} · {r.min[1]} min each</span></div>
              </div>
              <div className="text-right"><div className="text-3xl font-bold text-[#3ddc97]">{r.saved}</div><div className="text-sm text-white/55">released a month</div></div>
            </div>))}
        </div>
        <div className="mt-8 flex items-center gap-6 rounded-2xl bg-white/[.06] px-6 py-4 ring-1 ring-white/10">
          <div className="text-lg"><b>Total a month:</b> <span className="text-[#ff7a7a]">66h 40m</span> → <span className="text-[#3ddc97]">21h 15m</span> · <b className="text-[#3ddc97]">45h 25m released</b></div>
          <div className="text-sm text-white/50">Categories do not overlap; high-value exceptions keep their approval. Validate actual handling times and match quality in the pilot.</div>
        </div>
      </div>) },
    { rubric: "Economic Durability", body: (
      <div>
        <H k="Operating cost" t={<><span className="text-[#3ddc97]">{cad(BIZ.run)} a year</span> - about C$83 a month - to run.</>}
          sub="Build, deployment and handover contributed at no charge." />
        <div className="-mt-2 mb-6 inline-flex items-center gap-2 rounded-full bg-[#3ddc97]/15 px-4 py-2 text-[15px] text-[#3ddc97] ring-1 ring-[#3ddc97]/40">
          <BadgeCheck size={18} /> {cad(BIZ.run)} a year fits within the free credits cloud providers give nonprofits - so in practice it can cost nothing.
        </div>
        <div className="grid grid-cols-3 gap-8">
          <div>
            <div className="mb-3 font-semibold">Annual operating budget</div>
            {BIZ.budget.map(([l, v]) => (
              <div key={l} className="mb-2.5"><div className="flex justify-between text-sm text-white/75"><span>{l}</span><span>{cad(v)}</span></div>
                <div className="mt-1 h-2.5 rounded-full bg-white/10"><div className="h-full rounded-full bg-[#3b9cff]" style={{ width: `${(v / maxBudget) * 100}%` }} /></div></div>))}
            <div className="mt-3 text-sm text-white/55">{cad(BIZ.run)} ÷ {BIZ.txPerYear.toLocaleString()} transactions ≈ <b className="text-white">C${BIZ.perTx.toFixed(2)} each</b></div>
          </div>
          <div>
            <div className="mb-3 font-semibold">What it is worth</div>
            <div className="space-y-3">
              {[["C$55k salary + 20% benefits", "C$66k a year"], ["÷ 1,800 working hours", `C$${BIZ.rate} an hour`], [`× ${BIZ.released} hours released`, `≈ ${cad(BIZ.value)}`], ["− running cost", `− ${cad(BIZ.run)}`]].map(([l, v]) => (
                <div key={l} className="flex justify-between border-b border-white/10 pb-2 text-[15px]"><span className="text-white/70">{l}</span><b>{v}</b></div>))}
              <div className="flex justify-between text-xl"><span className="font-semibold">Net capacity value</span><b className="text-[#3ddc97]">≈ {cad(BIZ.net)}</b></div>
              <div className="text-sm text-white/50">This values staff capacity, not payroll savings.</div>
            </div>
          </div>
          <div>
            <div className="mb-3 font-semibold">Five years, 5% escalation</div>
            <div className="flex h-44 items-end gap-3">
              {BIZ.fiveYearByYear.map((v, k) => (
                <div key={k} className="flex flex-1 flex-col items-center">
                  <div className="text-xs font-semibold">{cad(v)}</div>
                  <div className="mt-1 w-full rounded-t-lg bg-gradient-to-t from-[#1f6fd1] to-[#3b9cff]" style={{ height: `${(v / 1216) * 120}px` }} />
                  <div className="mt-1 text-xs text-white/60">Year {k + 1}</div>
                </div>))}
            </div>
            <div className="mt-3 text-sm text-white/55">Total ≈ <b className="text-white">{cad(BIZ.fiveYear)}</b>. AI prices may fall; labour and integration costs may rise.</div>
          </div>
        </div>
      </div>) },
  ];
}

// Slide 1: the user-flow video (recorded from the animation). If the video file is not there, the same animation plays live.
function FlowVideo() {
  const [failed, setFailed] = useState(false);
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4">
      <div className="text-center"><div className="text-sm font-semibold uppercase tracking-[.2em] text-[#3b9cff]">WaterAid Canada · donation reconciliation</div>
        <div className="mt-2 text-4xl font-bold">A day with the assistant</div></div>
      <div className="w-full max-w-6xl overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-white/20">
        {!failed ? <video src="/media/user-flow.mp4" autoPlay muted loop playsInline controls className="block w-full" onError={() => setFailed(true)} />
          : <LiveFlow />}
      </div>
    </div>
  );
}

function LiveFlow() {
  const [t, setT] = useState(0);
  useEffect(() => {
    let raf = 0, start = performance.now();
    const total = duration(FLOW);
    const tick = (now: number) => { setT(((now - start) / 1000) % total); raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);
  return <Motion spec={FLOW} t={t} />;
}
