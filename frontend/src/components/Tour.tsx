import { useEffect, useLayoutEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { X } from "lucide-react";
import { api } from "../api";

// A one-minute guided tour: a spotlight on each part of the app with a short note. Starts once on first visit;
// the "Tour" button in the top bar replays it.
// route: where the step happens. "case" = the most urgent open item, so the tour shows a real review.
const STEPS: { sel: string; title: string; text: string; route?: string }[] = [
  { route: "/", sel: '[data-tour="piles"]', title: "Your work today", text: "Everything is already checked. These piles say what needs you: problems to investigate, matches that need a second look, and matches you can approve in one click." },
  { route: "/", sel: '[data-tour="run"]', title: "Run now", text: "It runs every morning at 06:00 by itself. Press this any time - after dropping new files, for example." },
  { route: "/queue", sel: '[data-tour="queue-row"]', title: "The review queue", text: "Everything still open, most urgent first. Each row is one gift traced across the donor system, Stripe, the bank and the ledger. Let's open the first one." },
  { route: "case", sel: '[data-tour="trace"]', title: "How the records connect", text: "Each card is one original row. Green lines mean the checks passed; a dashed red box is a record that is missing." },
  { route: "case", sel: '[data-tour="what"]', title: "What is wrong - and what to do", text: "The outcome in plain words, and the exact steps to fix it. 'What do these mean?' explains every outcome." },
  { route: "case", sel: '[data-tour="decision"]', title: "You decide", text: "Confirm, correct or reject (a reason is optional). Tick 'Teach the rules' if this is normal - the rule is learned and similar items fix themselves." },
  { route: "/", sel: '[data-tour="nav-/rules"]', title: "Rules & learning", text: "Everything the assistant has learned, with one-click Undo." },
  { route: "/", sel: '[data-tour="nav-/risk"]', title: "Risk & fraud", text: "Card testing, double charges, quick refunds... each pattern says what it looks like and what to do." },
  { route: "/", sel: '[data-tour="nav-/donors"]', title: "Donors", text: "Recurring and trusted donors, from their gift history - download the list to thank and steward them." },
  { route: "/", sel: '[data-tour="nav-/summary"]', title: "Audit report", text: "The audit report: every bank dollar explained, who decided what, and the tamper-proof trail." },
];

export default function Tour() {
  const [i, setI] = useState<number | null>(null);
  const [box, setBox] = useState<DOMRect | null>(null);
  const [caseId, setCaseId] = useState<number | null>(null);
  const loc = useLocation();
  const nav = useNavigate();
  useEffect(() => {
    const start = () => setI(0);
    window.addEventListener("start-tour", start);
    if (!localStorage.getItem("tourDone") && loc.pathname === "/") { const t = setTimeout(() => setI(0), 1200); return () => { clearTimeout(t); window.removeEventListener("start-tour", start); }; }
    return () => window.removeEventListener("start-tour", start);
  }, []);
  // Move to the page the step lives on (the first open item for the review steps), then find the element.
  useEffect(() => {
    if (i === null) return;
    const want = STEPS[i].route;
    if (want === "case") {
      if (caseId) { if (loc.pathname !== `/case/${caseId}`) nav(`/case/${caseId}`); }
      else api.get<any>("/api/cases?limit=1").then((r) => { const id = r.items?.[0]?.id; if (id) { setCaseId(id); nav(`/case/${id}`); } else setI(i + 1); });
    } else if (want && loc.pathname !== want) nav(want);
  }, [i, caseId]);
  useLayoutEffect(() => {
    if (i === null) return;
    setBox(null);
    let tries = 0;
    const find = () => {
      const el = document.querySelector(STEPS[i].sel) as HTMLElement | null;
      if (el) { el.scrollIntoView({ block: "center" }); setTimeout(() => setBox(el.getBoundingClientRect()), 120); }
      else if (tries++ < 20) setTimeout(find, 150);   // the page may still be loading
    };
    const t = setTimeout(find, 200);
    const onResize = () => { const el = document.querySelector(STEPS[i].sel); if (el) setBox(el.getBoundingClientRect()); };
    window.addEventListener("resize", onResize);
    return () => { clearTimeout(t); window.removeEventListener("resize", onResize); };
  }, [i, loc.pathname]);
  // Keyboard: → / Enter next, ← back, Esc to close.
  useEffect(() => {
    if (i === null) return;
    const k = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); i + 1 < STEPS.length ? setI(i + 1) : done(); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); if (i > 0) setI(i - 1); }
      else if (e.key === "Escape") done();
    };
    window.addEventListener("keydown", k, true);
    return () => window.removeEventListener("keydown", k, true);
  }, [i]);
  if (i === null) return null;
  const step = STEPS[i];
  const done = () => { localStorage.setItem("tourDone", "1"); setI(null); setCaseId(null); nav("/"); };
  const pad = 6;
  const tipTop = box ? (box.bottom + 190 > window.innerHeight ? Math.max(12, box.top - 190) : box.bottom + 12) : window.innerHeight / 2 - 90;
  const tipLeft = box ? Math.min(window.innerWidth - 380, Math.max(12, box.left)) : window.innerWidth / 2 - 180;
  return (
    <div className="fixed inset-0 z-[60]" role="dialog" aria-label="Guided tour">
      <svg className="absolute inset-0 h-full w-full" onClick={done}>
        <defs><mask id="tour-hole"><rect width="100%" height="100%" fill="white" />
          {box && <rect x={box.left - pad} y={box.top - pad} width={box.width + pad * 2} height={box.height + pad * 2} rx="10" fill="black" />}</mask></defs>
        <rect width="100%" height="100%" fill="rgba(15,23,42,.55)" mask="url(#tour-hole)" />
        {box && <rect x={box.left - pad} y={box.top - pad} width={box.width + pad * 2} height={box.height + pad * 2} rx="10" fill="none" stroke="#3b9cff" strokeWidth="3" />}
      </svg>
      <div className="card absolute w-[360px] p-4 shadow-2xl" style={{ top: tipTop, left: tipLeft }}>
        <div className="flex items-start justify-between gap-2">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-brand">Step {i + 1} of {STEPS.length}</div>
          <button className="text-muted hover:text-ink" onClick={done} aria-label="Close tour"><X size={16} /></button>
        </div>
        <div className="mt-1 font-semibold">{step.title}</div>
        <p className="mt-1 text-sm text-ink2">{step.text}</p>
        <div className="mt-3 flex items-center gap-1">
          {STEPS.map((_, k) => <span key={k} className={`h-1.5 rounded-full ${k === i ? "w-4 bg-brand" : "w-1.5 bg-line"}`} />)}
          <div className="flex-1" />
          <span className="mr-1 text-[10px] text-muted">← → keys</span>
          <button className="btn-ghost text-xs" onClick={done}>Skip</button>
          {i > 0 && <button className="btn-outline py-1 text-xs" onClick={() => setI(i - 1)}>Back</button>}
          <button className="btn-primary py-1 text-xs" onClick={() => (i + 1 < STEPS.length ? setI(i + 1) : done())}>{i + 1 < STEPS.length ? "Next" : "Finish"}</button>
        </div>
      </div>
    </div>
  );
}
