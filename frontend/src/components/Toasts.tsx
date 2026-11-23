import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { useApp } from "../store";

const KIND = {
  ok: { icon: CheckCircle2, color: "#0ca30c", title: "Done" },
  err: { icon: AlertTriangle, color: "#d03b3b", title: "Needs your attention" },
  info: { icon: Info, color: "#006bd9", title: "Heads up" },
} as const;

export default function Toasts() {
  const { toasts, dismiss } = useApp();
  return (
    <div className="pointer-events-none fixed right-5 top-16 z-50 flex w-[380px] flex-col gap-2" aria-live="polite">
      {toasts.map((t) => {
        const k = (KIND as any)[t.kind] || KIND.ok;
        const [head, ...rest] = t.msg.split(/ · | - (?=[A-Z0-9])/);
        const title = t.title || (rest.length ? head : k.title);
        const body = t.title ? t.msg : rest.length ? rest.join(" · ") : head;
        return (
          <div key={t.id} role="status" className="toast-in pointer-events-auto overflow-hidden rounded-xl border border-line bg-card shadow-xl">
            <div className="flex gap-3 p-3.5">
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full" style={{ background: k.color + "1f", color: k.color }}><k.icon size={18} /></div>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold text-ink">{title}</div>
                <div className="mt-0.5 text-[13px] leading-snug text-ink2">{body}</div>
              </div>
              <button onClick={() => dismiss(t.id)} className="h-6 w-6 shrink-0 rounded-md text-muted hover:bg-black/5 hover:text-ink" aria-label="Dismiss"><X size={14} className="mx-auto" /></button>
            </div>
            <div className="h-1 w-full bg-black/5"><div className="toast-bar h-full" style={{ background: k.color, animationDuration: `${t.ms}ms` }} /></div>
          </div>
        );
      })}
    </div>
  );
}
