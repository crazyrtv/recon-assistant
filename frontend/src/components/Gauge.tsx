export default function Gauge({ value, label, size = 180 }: { value: number; label: string; size?: number }) {
  const r = 70, cx = 90, cy = 90;
  const a = Math.PI * (1 - Math.max(0, Math.min(100, value)) / 100);
  const x = cx + r * Math.cos(a), y = cy - r * Math.sin(a);
  const col = value >= 95 ? "#0ca30c" : value >= 75 ? "#006bd9" : value >= 40 ? "#c98500" : "#d03b3b";
  return (
    <svg viewBox="0 0 180 112" width={size} role="img" aria-label={`${value} out of 100: ${label}`}>
      <path d="M20 90 A70 70 0 0 1 160 90" fill="none" style={{ stroke: "rgb(var(--line))" }} strokeWidth="14" strokeLinecap="round" />
      {value > 0 && <path d={`M20 90 A70 70 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}`} fill="none" stroke={col} strokeWidth="14" strokeLinecap="round" />}
      <text x="90" y="80" textAnchor="middle" fontSize="30" fontWeight="700" style={{ fill: "rgb(var(--ink))" }}>{value}</text>
      <text x="90" y="104" textAnchor="middle" fontSize="12" style={{ fill: "rgb(var(--ink2))" }}>{label}</text>
    </svg>
  );
}
