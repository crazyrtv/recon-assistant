import { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Circle, CircleDashed, Info, Lightbulb, Loader2, ShieldCheck, Sparkles, XCircle, Gift } from "lucide-react";
import { BAND, CHECK, ROUTE, SEVERITY, SOURCE, SourceKey, STATUS_VIS, TONE_BG, TONE_CALLOUT, fmtMoney, CHANNEL } from "../theme";
import { useApp } from "../store";

export function StatusChip({ code, size = "sm", label }: { code: string; size?: "xs" | "sm" | "md"; label?: string }) {
  const { statuses } = useApp();
  const v = STATUS_VIS[code] || { tone: "info", icon: Info };
  const Icon = v.icon;
  const text = label || statuses[code]?.label || code;
  const meaning = statuses[code]?.meaning;
  const sz = size === "md" ? "text-sm px-2.5 py-1 gap-1.5" : size === "xs" ? "text-[11px] px-1.5 py-0.5 gap-1" : "text-xs px-2 py-0.5 gap-1";
  return (
    <span title={meaning} className={`inline-flex items-center whitespace-nowrap rounded-full font-medium ring-1 ring-inset ${TONE_BG[v.tone]} ${sz}`}>
      <Icon size={size === "md" ? 15 : 12} strokeWidth={2.2} />
      {text}
    </span>
  );
}

export function Tone({ tone, children, icon: Icon }: { tone: string; children: ReactNode; icon?: any }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE_BG[tone] || TONE_BG.info}`}>
      {Icon && <Icon size={12} strokeWidth={2.2} />}
      {children}
    </span>
  );
}

export function RouteChip({ route }: { route: string }) {
  const r = (ROUTE as any)[route];
  if (!r) return null;
  const Icon = r.icon;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-ink2 whitespace-nowrap">
      <span className="h-2 w-2 rounded-full" style={{ background: r.color }} />
      <Icon size={12} /> {r.short}
    </span>
  );
}

export function ReviewChip({ state, by }: { state: string; by?: string | null }) {
  const m: Record<string, [string, any, string]> = {
    pending: ["info", CircleDashed, "Pending"],
    accepted: ["good", CheckCircle2, "Done"],
    corrected: ["good", CheckCircle2, "Done · corrected"],
    rejected: ["critical", XCircle, "Sent back"],
  };
  const [tone, icon, label] = m[state] || m.pending;
  return <Tone tone={tone} icon={icon}>{label}{by ? ` · ${by.split(" ")[0]}` : ""}</Tone>;
}

export function CheckBadge({ result }: { result: string }) {
  const c = (CHECK as any)[result] || CHECK.info;
  const icon = result === "pass" ? CheckCircle2 : result === "fail" ? XCircle : result === "warn" ? AlertTriangle : Info;
  return <Tone tone={c.tone} icon={icon}>{c.label}</Tone>;
}

export function Confidence({ value, wide = false }: { value: number; wide?: boolean }) {
  const pct = Math.round(value * 100);
  return (
    <div className={`flex items-center gap-2 ${wide ? "w-40" : "w-28"}`} title={`Confidence ${pct}% - open the item to see how it is calculated`}>
      <div className="relative h-1.5 flex-1 rounded-full bg-black/[.07]">
        <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${pct}%`, background: pct >= 90 ? "#2a78d6" : pct >= 70 ? "#5598e7" : "#9ec5f4" }} />
      </div>
      <span className="num w-9 text-right text-xs font-medium text-ink2">{pct}%</span>
    </div>
  );
}

export function Money({ v, ccy, className = "" }: { v: number | null | undefined; ccy?: string; className?: string }) {
  return <span className={`num ${v !== null && v !== undefined && v < 0 ? "text-[#a32626]" : ""} ${className}`}>{fmtMoney(v, ccy)}</span>;
}

export function SourceBadge({ src, withSystem = false }: { src: SourceKey; withSystem?: boolean }) {
  const s = SOURCE[src];
  const Icon = s.icon;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-semibold" >
      <span className="grid h-5 w-5 place-items-center rounded-md text-white" style={{ background: s.color }}>
        <Icon size={12} strokeWidth={2.4} />
      </span>
      {s.short}
      {withSystem && <span className="font-normal text-muted">· {s.system}</span>}
    </span>
  );
}

export function FlagPill({ f }: { f: { severity: string; label: string; detail?: string; code?: string } }) {
  const tone = (SEVERITY as any)[f.severity] || "info";
  return (
    <span title={f.detail || f.label} className={`inline-flex max-w-full items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ${TONE_BG[tone]}`}>
      <AlertTriangle size={11} className="shrink-0" /> <span className="truncate">{f.label}</span>
    </span>
  );
}

export function AiBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-gradient-to-r from-[#6250d6]/15 to-[#2a78d6]/15 px-1.5 py-0.5 text-[11px] font-semibold text-[#4a3aa7]">
      <Sparkles size={11} /> AI
    </span>
  );
}

export function Card({ title, subtitle, actions, children, className = "", pad = true }:
  { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-line/70 px-4 py-3">
          <div>
            {title && <h3 className="text-sm font-semibold text-ink">{title}</h3>}
            {subtitle && <p className="mt-0.5 text-xs text-ink2">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={pad ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function StatTile({ label, value, sub, icon: Icon, accent = "#2a78d6", onClick }:
  { label: string; value: ReactNode; sub?: ReactNode; icon?: any; accent?: string; onClick?: () => void }) {
  return (
    <button onClick={onClick} disabled={!onClick} className={`card group relative overflow-hidden p-4 text-left ${onClick ? "hover:border-brand/40 hover:shadow-md transition cursor-pointer" : "cursor-default"}`}>
      <span className="absolute inset-y-0 left-0 w-1" style={{ background: accent }} />
      <div className="flex items-center justify-between">
        <span className="label">{label}</span>
        {Icon && <Icon size={16} className="text-muted" />}
      </div>
      <div className="num mt-2 text-2xl font-semibold tracking-tight text-ink">{value}</div>
      {sub && <div className="mt-1 text-xs text-ink2">{sub}</div>}
    </button>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 p-6 text-sm text-ink2">
      <Loader2 className="animate-spin" size={16} /> {label}...
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="grid place-items-center rounded-xl border border-dashed border-line p-10 text-center">
      <div className="text-sm font-semibold">{title}</div>
      {children && <div className="mt-1 max-w-md text-xs text-ink2">{children}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-ink2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Seg<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; count?: number }[] }) {
  return (
    <div className="inline-flex rounded-lg border border-line bg-card p-0.5">
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-sm transition ${value === o.value ? "bg-ink text-white" : "text-ink2 hover:bg-black/5"}`}>
          {o.label}
          {o.count !== undefined && <span className={`num rounded px-1 text-[11px] ${value === o.value ? "bg-white/20" : "bg-black/5"}`}>{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function BandChip({ band }: { band?: string | null; confidence?: number; showPct?: boolean }) {
  const b = BAND[band || "likely"] || BAND.likely;
  const icon = b.label === "High" ? ShieldCheck : b.label === "Low" ? XCircle : AlertTriangle;
  return (
    <span title={`Confidence ${b.label}: ${b.text}`}>
      <Tone tone={b.tone} icon={icon}>{b.label}</Tone>
    </span>
  );
}

export function ChannelBadge({ channel }: { channel?: string | null }) {
  if (!channel) return null;
  const c = CHANNEL[channel] || { label: channel, color: "#8a8985", icon: Gift };
  const I = c.icon;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: c.color + "1a", color: c.color }}>
      <I size={11} strokeWidth={2.4} />{c.label}
    </span>
  );
}

const STEP_ICON: Record<string, any> = { do: Circle, fact: Info, tip: Lightbulb, warn: AlertTriangle };

export function OutcomeCallout({ code, meta, guidance }: { code: string; meta: { label: string; meaning: string; action: string }; guidance?: any[] }) {
  const v = STATUS_VIS[code] || { tone: "info", icon: Info };
  const c = TONE_CALLOUT[v.tone];
  const Icon = v.icon;
  const steps = guidance && guidance.length ? guidance : [{ text: meta.action, kind: "do" }];
  return (
    <div className={`overflow-hidden rounded-xl ${c.bg}`} style={{ borderLeft: `5px solid ${c.bar}` }}>
      <div className="flex items-start gap-3 p-4">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-white" style={{ background: c.bar }}><Icon size={20} /></div>
        <div className="min-w-0 flex-1">
          <div className={`text-sm font-semibold ${c.ink}`}>{meta.label}</div>
          <div className="mt-0.5 text-sm text-ink">{meta.meaning}</div>
        </div>
      </div>
      <div className="border-t border-black/5 bg-card/60 px-4 py-3 dark:border-white/10">
        <div className="label mb-2">What to do</div>
        <ol className="space-y-2">
          {steps.map((s: any, i: number) => {
            const I = s.done ? CheckCircle2 : STEP_ICON[s.kind || "do"] || Circle;
            const col = s.done ? "#0ca30c" : s.kind === "warn" ? "#d03b3b" : s.kind === "tip" ? "#c98500" : s.kind === "fact" ? "#2a78d6" : c.bar;
            return (
              <li key={i} className="flex gap-2.5 text-sm">
                <I size={17} className="mt-0.5 shrink-0" style={{ color: col }} />
                <div className={s.done ? "text-ink2" : "text-ink"}>
                  <span className={s.kind === "warn" ? "font-semibold" : ""}>{s.text}</span>
                  {s.why && <div className="text-xs text-muted">{s.why}</div>}
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
