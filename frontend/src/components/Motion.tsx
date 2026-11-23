/* A tiny, deterministic animation engine for diagrams.
   Everything is a function of time t (seconds), so the same scene plays live in the app
   and can be recorded frame by frame into GIF / MP4. */
import { Fragment } from "react";

export type MNode = {
  id: string; x: number; y: number; w: number; h: number; title: string; sub?: string; icon?: any; color: string;
  appear?: number; steps?: string[]; plug?: boolean; avatars?: string[]; kind?: "box" | "file" | "group";
};
export type MEdge = { id: string; from: string; to: string; via?: [number, number][]; fromSide?: Side; toSide?: Side; dashed?: boolean; color?: string };
export type MPacket = { edge: string; label?: string; color?: string; delay?: number; dur?: number; reverse?: boolean };
export type MScene = {
  t0: number; t1: number; title: string; text: string; on: string[]; edges?: string[]; packets?: MPacket[];
  badges?: Record<string, string | ((p: number) => string)>; meter?: Record<string, number>; step?: Record<string, number>; plugs?: boolean;
};
export type MSpec = { title: string; subtitle: string; width: number; height: number; nodes: MNode[]; edges: MEdge[]; scenes: MScene[]; brand?: string };
type Side = "l" | "r" | "t" | "b";

const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const ease = (p: number) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2);

function anchor(n: MNode, side: Side): [number, number] {
  if (side === "l") return [n.x, n.y + n.h / 2];
  if (side === "r") return [n.x + n.w, n.y + n.h / 2];
  if (side === "t") return [n.x + n.w / 2, n.y];
  return [n.x + n.w / 2, n.y + n.h];
}

function autoSides(a: MNode, b: MNode): [Side, Side] {
  const dx = b.x + b.w / 2 - (a.x + a.w / 2), dy = b.y + b.h / 2 - (a.y + a.h / 2);
  if (Math.abs(dx) >= Math.abs(dy) * 0.6) return dx > 0 ? ["r", "l"] : ["l", "r"];
  return dy > 0 ? ["b", "t"] : ["t", "b"];
}

export function edgePoints(e: MEdge, nodes: Record<string, MNode>): [number, number][] {
  const a = nodes[e.from], b = nodes[e.to];
  const [sa, sb] = e.fromSide && e.toSide ? [e.fromSide, e.toSide] : autoSides(a, b);
  const p0 = anchor(a, e.fromSide || sa), p1 = anchor(b, e.toSide || sb);
  if (e.via) return [p0, ...e.via, p1];
  if ((sa === "r" || sa === "l") && (sb === "l" || sb === "r")) {
    const mx = (p0[0] + p1[0]) / 2;
    return Math.abs(p0[1] - p1[1]) < 2 ? [p0, p1] : [p0, [mx, p0[1]], [mx, p1[1]], p1];
  }
  const my = (p0[1] + p1[1]) / 2;
  return Math.abs(p0[0] - p1[0]) < 2 ? [p0, p1] : [p0, [p0[0], my], [p1[0], my], p1];
}

function pathD(pts: [number, number][], r = 10): string {
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], [x2, y2] = pts[i + 1];
    const l1 = Math.hypot(x1 - x0, y1 - y0), l2 = Math.hypot(x2 - x1, y2 - y1);
    const rr = Math.min(r, l1 / 2, l2 / 2);
    const ax = x1 - ((x1 - x0) / l1) * rr, ay = y1 - ((y1 - y0) / l1) * rr;
    const bx = x1 + ((x2 - x1) / l2) * rr, by = y1 + ((y2 - y1) / l2) * rr;
    d += ` L${ax},${ay} Q${x1},${y1} ${bx},${by}`;
  }
  const last = pts[pts.length - 1];
  return d + ` L${last[0]},${last[1]}`;
}

function pointAt(pts: [number, number][], p: number): [number, number] {
  const seg = pts.slice(1).map((q, i) => Math.hypot(q[0] - pts[i][0], q[1] - pts[i][1]));
  const total = seg.reduce((a, b) => a + b, 0);
  let d = clamp(p) * total;
  for (let i = 0; i < seg.length; i++) {
    if (d <= seg[i] || i === seg.length - 1) {
      const f = seg[i] ? d / seg[i] : 0;
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f];
    }
    d -= seg[i];
  }
  return pts[pts.length - 1];
}

// Text fitting without measuring the DOM (keeps recording deterministic): ~0.56em per character.
const CW = 0.52;
function fit(text: string, width: number, size: number, min = 9): [string, number] {
  let fs = size;
  while (text.length * fs * CW > width && fs > min) fs -= 0.5;
  if (text.length * fs * CW <= width) return [text, fs];
  const n = Math.max(4, Math.floor(width / (fs * CW)) - 1);
  return [text.slice(0, n).trimEnd() + "…", fs];
}
function wrap(text: string, width: number, size: number, maxLines = 2): string[] {
  const per = Math.max(8, Math.floor(width / (size * CW)));
  const words = text.split(" ");
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    if ((cur + " " + w).trim().length > per) { lines.push(cur.trim()); cur = w; } else cur = (cur + " " + w).trim();
  }
  if (cur) lines.push(cur);
  if (lines.length > maxLines) {
    const keep = lines.slice(0, maxLines);
    keep[maxLines - 1] = fit(lines.slice(maxLines - 1).join(" "), width, size, size)[0];
    return keep;
  }
  return lines;
}

const LIGHT = { bg: "#fcfcfb", grid: "#eeede9", node: "#ffffff", stroke: "#e2e1dc", ink: "#0b0b0b", ink2: "#52514e", idle: "#cfcec9",
  step: "#f3f2ee", cap: "#ffffff", capLine: "#e7e6e2", badge: "#0b0b0b", badgeInk: "#ffffff", dotOff: "#dddcd7", logo: "/brand/wateraid-logo.png" };
const DARKP = { bg: "#141413", grid: "#21211f", node: "#1e1e1d", stroke: "#3a3a37", ink: "#f0efec", ink2: "#c3c2b7", idle: "#4a4a45",
  step: "#2a2a27", cap: "#1b1b1a", capLine: "#3a3a37", badge: "#f0efec", badgeInk: "#141413", dotOff: "#45453f", logo: "/brand/wateraid-logo-white.png" };

export function duration(spec: MSpec) {
  return Math.max(...spec.scenes.map((s) => s.t1));
}

export function sceneAt(spec: MSpec, t: number) {
  const i = spec.scenes.findIndex((s) => t >= s.t0 && t < s.t1);
  return i < 0 ? spec.scenes.length - 1 : i;
}

export default function Motion({ spec, t, dark = false }: { spec: MSpec; t: number; dark?: boolean }) {
  const P = dark ? DARKP : LIGHT;
  const nodes = Object.fromEntries(spec.nodes.map((n) => [n.id, n]));
  const si = sceneAt(spec, t);
  const sc = spec.scenes[si];
  const local = clamp((t - sc.t0) / (sc.t1 - sc.t0));
  const visible = (n: MNode) => (n.appear ?? 0) <= t;
  const activeEdges = new Set(sc.edges || (sc.packets || []).map((p) => p.edge));
  const brand = spec.brand || "#006bd9";
  return (
    <svg viewBox={`0 0 ${spec.width} ${spec.height}`} width="100%" style={{ display: "block", fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif" }}>
      <defs>
        <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke={P.grid} strokeWidth="1" /></pattern>
        <filter id="glow" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="0" stdDeviation="7" floodColor={brand} floodOpacity="0.45" /></filter>
        <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#000" floodOpacity="0.08" /></filter>
      </defs>
      <rect width={spec.width} height={spec.height} fill={P.bg} />
      <rect width={spec.width} height={spec.height} fill="url(#grid)" />
      <text x="28" y="38" fontSize="20" fontWeight="700" fill={P.ink}>{spec.title}</text>
      <text x="28" y="58" fontSize="12" fill={P.ink2}>{spec.subtitle}</text>
      <image href={P.logo} x={spec.width - 158} y="18" width="130" height="40" preserveAspectRatio="xMaxYMid meet" />

      {/* groups */}
      {spec.nodes.filter((n) => n.kind === "group" && visible(n)).map((g) => (
        <g key={g.id}>
          <rect x={g.x} y={g.y} width={g.w} height={g.h} rx="16" fill={g.color} fillOpacity="0.05" stroke={g.color} strokeOpacity="0.25" strokeDasharray="6 5" />
          <text x={g.x + 12} y={g.y + 18} fontSize="10" fontWeight="700" fill={g.color} letterSpacing="1">{g.title.toUpperCase()}</text>
        </g>
      ))}

      {/* edges */}
      {spec.edges.map((e) => {
        const a = nodes[e.from], b = nodes[e.to];
        if (!a || !b || !visible(a) || !visible(b)) return null;
        const pts = edgePoints(e, nodes);
        const on = activeEdges.has(e.id);
        return (
          <path key={e.id} d={pathD(pts)} fill="none" stroke={on ? e.color || brand : P.idle} strokeWidth={on ? 2.5 : 1.5}
            strokeDasharray={e.dashed ? "6 5" : on ? "8 6" : undefined} strokeDashoffset={on ? -t * 40 : 0} opacity={on ? 1 : 0.8} markerEnd="" />
        );
      })}

      {/* nodes */}
      {spec.nodes.filter((n) => n.kind !== "group" && visible(n)).map((n) => {
        const on = sc.on.includes(n.id);
        const appearP = clamp((t - (n.appear ?? 0)) / 0.5);
        const sc0 = (0.9 + 0.1 * ease(appearP)) * (on ? 1 + 0.03 * Math.sin(Math.min(1, local * 3) * Math.PI) : 1);
        const cx = n.x + n.w / 2, cy = n.y + n.h / 2;
        const badge = sc.badges?.[n.id];
        const badgeText = typeof badge === "function" ? badge(local) : badge;
        const meter = sc.meter?.[n.id];
        const Icon = n.icon;
        return (
          <g key={n.id} opacity={appearP} transform={`translate(${cx} ${cy}) scale(${sc0}) translate(${-cx} ${-cy})`} filter={on ? "url(#glow)" : "url(#soft)"}>
            <rect x={n.x} y={n.y} width={n.w} height={n.h} rx={n.kind === "file" ? 10 : 14} fill={P.node} stroke={on ? n.color : P.stroke} strokeWidth={on ? 2 : 1} />
            <rect x={n.x} y={n.y + 10} width="4" height={Math.min(n.h - 20, 40)} rx="2" fill={n.color} />
            {Icon && (
              <g>
                <circle cx={n.x + 26} cy={n.y + 26} r="15" fill={n.color} fillOpacity={on ? 1 : 0.12} />
                <Icon x={n.x + 17} y={n.y + 17} width={18} height={18} color={on ? "#fff" : n.color} strokeWidth={2.2} />
              </g>
            )}
            {(() => {
              const tx = n.x + (Icon ? 50 : 14), tw = n.w - (Icon ? 50 : 14) - 10;
              const [title, tfs] = fit(n.title, tw - 8, 12.5, 10);
              const room = n.steps || n.avatars ? 1 : Math.max(1, Math.min(3, Math.floor((n.h - 30) / 12)));
              const subLines = n.sub ? wrap(n.sub, tw, 10, room) : [];
              return (
                <>
                  <text x={tx} y={n.y + 23} fontSize={tfs} fontWeight="700" fill={P.ink}>{title}</text>
                  {subLines.map((l, i) => <text key={i} x={tx} y={n.y + 38 + i * 12} fontSize="10" fill={P.ink2}>{l}</text>)}
                </>
              );
            })()}
            {n.plug && sc.plugs && (
              <g transform={`translate(${n.x + n.w - 18} ${n.y - 8})`}>
                <circle r="11" fill="#c98500" /><text textAnchor="middle" y="4" fontSize="12" fill="#fff" fontWeight="700">+</text>
              </g>
            )}
            {n.steps && n.steps.map((s, i) => {
              const cur = sc.step?.[n.id];
              const lit = cur !== undefined && i <= cur;
              const now = cur === i;
              return (
                <g key={s}>
                  <rect x={n.x + 12} y={n.y + 52 + i * 26} width={n.w - 24} height="20" rx="6" fill={lit ? n.color : P.step} fillOpacity={now ? 1 : lit ? 0.35 : 1} />
                  <text x={n.x + 22} y={n.y + 66 + i * 26} fontSize="10.5" fontWeight={now ? 700 : 500} fill={now ? "#fff" : P.ink}>{fit(`${i + 1}. ${s}`, n.w - 44, 10.5)[0]}</text>
                </g>
              );
            })}
            {n.avatars && (
              <g>{n.avatars.map((a, i) => (
                <g key={a} transform={`translate(${n.x + 18 + i * 30} ${n.y + n.h - 22})`}>
                  <circle r="12" fill={["#006bd9", "#1baf7a", "#6250d6", "#eb6834"][i % 4]} />
                  <text textAnchor="middle" y="4" fontSize="9" fontWeight="700" fill="#fff">{a}</text>
                  {on && local > 0.25 + i * 0.15 && <g transform="translate(9 -9)"><circle r="6" fill="#0ca30c" /><path d="M-3 0 L-1 2 L3 -2" stroke="#fff" strokeWidth="1.6" fill="none" /></g>}
                </g>
              ))}</g>
            )}
            {meter !== undefined && on && (
              <g>
                <rect x={n.x + 14} y={n.y + n.h - 18} width={n.w - 28} height="7" rx="3.5" fill="#ecebe7" />
                <rect x={n.x + 14} y={n.y + n.h - 18} width={(n.w - 28) * meter * ease(clamp(local * 1.6))} height="7" rx="3.5" fill={n.color} />
              </g>
            )}
            {badgeText && on && (() => {
              const bw = Math.min(360, Math.max(n.w - 16, badgeText.length * 10.5 * CW + 28));
              const bx = Math.max(8, Math.min(spec.width - bw - 8, cx - bw / 2));
              return (
                <g opacity={clamp(local * 4)}>
                  <rect x={bx} y={n.y + n.h + 6} width={bw} height="24" rx="12" fill={P.badge} />
                  <text x={bx + bw / 2} y={n.y + n.h + 22} textAnchor="middle" fontSize="10.5" fontWeight="600" fill={P.badgeInk}>{badgeText}</text>
                </g>
              );
            })()}
          </g>
        );
      })}

      {/* packets */}
      {(sc.packets || []).map((p, i) => {
        const e = spec.edges.find((x) => x.id === p.edge);
        if (!e) return null;
        const pts = edgePoints(e, nodes);
        const dur = p.dur ?? 1.4;
        const start = sc.t0 + (p.delay ?? 0);
        let q = (t - start) / dur;
        if (q < 0 || q > 1.15) return null;
        q = ease(clamp(q));
        const [x, y] = pointAt(p.reverse ? [...pts].reverse() : pts, q);
        const col = p.color || e.color || brand;
        const w = p.label ? Math.max(44, p.label.length * 6.3 + 18) : 14;
        return (
          <g key={i} transform={`translate(${x} ${y})`}>
            <circle r="14" fill={col} opacity="0.16" />
            {p.label ? (
              <g><rect x={-w / 2} y="-11" width={w} height="22" rx="11" fill={col} /><text textAnchor="middle" y="4" fontSize="10.5" fontWeight="700" fill="#fff">{p.label}</text></g>
            ) : <circle r="6" fill={col} />}
          </g>
        );
      })}

      {/* caption */}
      <g>
        <rect x="0" y={spec.height - 92} width={spec.width} height="92" fill={P.cap} />
        <line x1="0" x2={spec.width} y1={spec.height - 92} y2={spec.height - 92} stroke={P.capLine} />
        <rect x="0" y={spec.height - 92} width={spec.width * ((t) / duration(spec))} height="3" fill={brand} />
        <circle cx="52" cy={spec.height - 46} r="22" fill={brand} />
        <text x="52" y={spec.height - 40} textAnchor="middle" fontSize="16" fontWeight="700" fill="#fff">{si + 1}</text>
        <text x="90" y={spec.height - 58} fontSize="17" fontWeight="700" fill={P.ink}>{fit(sc.title, spec.width - 330, 17)[0]}</text>
        {wrap(sc.text, spec.width - 90 - 40 - spec.scenes.length * 16 - 20, 12.5, 2).map((l, i) => (
          <text key={i} x="90" y={spec.height - 37 + i * 16} fontSize="12.5" fill={P.ink2}>{l}</text>
        ))}
        {spec.scenes.map((s, i) => (
          <Fragment key={i}><circle cx={spec.width - 30 - (spec.scenes.length - 1 - i) * 16} cy={spec.height - 46} r="4.5" fill={i === si ? brand : i < si ? "#9ec5f4" : P.dotOff} /></Fragment>
        ))}
      </g>
    </svg>
  );
}
