import {
  AlertTriangle, ArrowLeftRight, BadgeCheck, BookX, Calculator, CheckCircle2, CircleHelp, Clock, Copy, CreditCard, FileQuestion,
  HelpCircle, Landmark, Layers, Percent, Repeat2, RotateCcw, Scale, ShieldAlert, Siren, Truck, Undo2, UserX,
  Gift, CreditCard as Card, Building2, BookOpen, FileWarning, TrendingUp, HandHeart, FileText,
} from "lucide-react";

// Status palette (reserved for state; never reused for series) + icon + label, never colour alone.
export const STATUS_COLOR = { good: "#0ca30c", info: "#2a78d6", warning: "#c98500", serious: "#d9622c", critical: "#d03b3b" };

export const STATUS_VIS: Record<string, { tone: keyof typeof STATUS_COLOR; icon: any }> = {
  MATCHED: { tone: "good", icon: CheckCircle2 },
  MATCHED_TIMING: { tone: "good", icon: Clock },
  IN_TRANSIT: { tone: "info", icon: Truck },
  DUPLICATE: { tone: "warning", icon: Copy },
  DOUBLE_CHARGE: { tone: "critical", icon: Repeat2 },
  MISSING_DONATION: { tone: "critical", icon: UserX },
  MISSING_PROCESSOR: { tone: "critical", icon: CreditCard },
  AMOUNT_MISMATCH: { tone: "critical", icon: Calculator },
  AMBIGUOUS: { tone: "serious", icon: HelpCircle },
  MISSING_DEPOSIT: { tone: "critical", icon: Landmark },
  CHARGEBACK: { tone: "critical", icon: ShieldAlert },
  PAD_RETURN: { tone: "critical", icon: Undo2 },
  REFUND: { tone: "serious", icon: RotateCcw },
  FX: { tone: "serious", icon: ArrowLeftRight },
  FEE_ANOMALY: { tone: "serious", icon: Percent },
  DEPOSIT_VARIANCE: { tone: "serious", icon: Scale },
  PAYOUT_VARIANCE: { tone: "serious", icon: Layers },
  UNIDENTIFIED_DEPOSIT: { tone: "critical", icon: FileQuestion },
  GL_ISSUE: { tone: "serious", icon: BookX },
  INVALID_DATA: { tone: "critical", icon: FileWarning },
  STOCK_PENDING_SALE: { tone: "info", icon: TrendingUp },
  UNUSUAL: { tone: "critical", icon: Siren },
};

export const TONE_BG: Record<string, string> = {
  good: "bg-[#0ca30c]/10 text-[#086b08] ring-[#0ca30c]/25 dark:bg-[#0ca30c]/20 dark:ring-[#0ca30c]/40",
  info: "bg-[#2a78d6]/10 text-[#1c5cab] ring-[#2a78d6]/25 dark:bg-[#3987e5]/20 dark:ring-[#3987e5]/40",
  warning: "bg-[#fab219]/15 text-[#7a5200] ring-[#fab219]/40 dark:bg-[#fab219]/20",
  serious: "bg-[#ec835a]/15 text-[#9a3d14] ring-[#ec835a]/40 dark:bg-[#ec835a]/20",
  critical: "bg-[#d03b3b]/10 text-[#a32626] ring-[#d03b3b]/25 dark:bg-[#d03b3b]/25 dark:ring-[#d03b3b]/45",
};

// Callout (big, colourful) version of each tone for "what this means / what to do".
export const TONE_CALLOUT: Record<string, { bar: string; bg: string; ink: string }> = {
  good: { bar: "#0ca30c", bg: "bg-[#0ca30c]/[.07] dark:bg-[#0ca30c]/[.14]", ink: "text-[#086b08]" },
  info: { bar: "#2a78d6", bg: "bg-[#2a78d6]/[.07] dark:bg-[#3987e5]/[.14]", ink: "text-[#1c5cab]" },
  warning: { bar: "#c98500", bg: "bg-[#fab219]/[.10] dark:bg-[#fab219]/[.14]", ink: "text-[#7a5200]" },
  serious: { bar: "#d9622c", bg: "bg-[#ec835a]/[.10] dark:bg-[#ec835a]/[.14]", ink: "text-[#9a3d14]" },
  critical: { bar: "#d03b3b", bg: "bg-[#d03b3b]/[.07] dark:bg-[#d03b3b]/[.16]", ink: "text-[#a32626]" },
};

// How sure the assistant is that its outcome is right - three plain levels, no percentages.
export const BAND: Record<string, { label: string; tone: string; text: string; range: string }> = {
  certain: { label: "High", tone: "good", range: "High", text: "Every check passed - or only a small, explained gap such as money arriving a day later. Safe to approve." },
  very_likely: { label: "High", tone: "good", range: "High", text: "Every check passed - or only a small, explained gap such as money arriving a day later. Safe to approve." },
  likely: { label: "Medium", tone: "warning", range: "Medium", text: "Good evidence, but something is not fully explained. Read 'What to do' before deciding." },
  unsure: { label: "Low", tone: "critical", range: "Low", text: "The rules could not settle it. A person decides; Ask AI can suggest." },
};

// Categorical identity for the four sources (validated: adjacent CVD dE >= 9.2). Always shown with icon + text.
export const SOURCE = {
  gift: { label: "Donor system", short: "Gift", color: "#2a78d6", icon: Gift, system: "Fundraise Up / Raiser's Edge" },
  proc: { label: "Payment processor", short: "Processor", color: "#eb6834", icon: Card, system: "Stripe / CanadaHelps / PAD" },
  bank: { label: "Bank", short: "Bank", color: "#1baf7a", icon: Building2, system: "Bank statement" },
  gl: { label: "General ledger", short: "GL", color: "#6250d6", icon: BookOpen, system: "Accounting ledger" },
} as const;
export type SourceKey = keyof typeof SOURCE;

export const ROUTE = {
  bulk: { label: "Ready for bulk approval", short: "Bulk approve", color: "#1baf7a", icon: BadgeCheck },
  signoff: { label: "Needs individual sign-off", short: "Sign-off", color: "#2a78d6", icon: CheckCircle2 },
  exception: { label: "Exception - investigate", short: "Exception", color: "#eb6834", icon: AlertTriangle },
} as const;

export const SEVERITY = { high: "critical", medium: "serious", low: "info" } as const;

export const CHECK = {
  pass: { tone: "good", label: "Pass" },
  info: { tone: "info", label: "Note" },
  warn: { tone: "warning", label: "Warning" },
  fail: { tone: "critical", label: "Fail" },
} as const;

export const METHOD_LABEL: Record<string, string> = {
  reviewer: "Confirmed by reviewer", ref_exact: "Same reference", ref_normalized: "Same reference (re-formatted)",
  ref_extracted: "Reference in bank narrative", ref_alias: "Reference alias rule", payout_id: "Payout id", ref_fuzzy: "Reference typo + amount",
  batch_sum: "Batch total", name_amount: "Name + amount + date", amount_date: "Amount + date", amount_date_fungible: "Identical items",
  duplicate: "Repeated row", none: "Unlinked",
};

export const fmtMoney = (n: number | null | undefined, ccy = "", dp = 2) =>
  n === null || n === undefined ? "–" : `${n < 0 ? "−" : ""}$${Math.abs(n).toLocaleString("en-CA", { minimumFractionDigits: dp, maximumFractionDigits: dp })}${ccy ? " " + ccy : ""}`;
export const fmtPct = (n: number | null | undefined, dp = 0) => (n === null || n === undefined ? "–" : `${(n * 100).toFixed(dp)}%`);
export const fmtInt = (n: number | null | undefined) => (n === null || n === undefined ? "–" : n.toLocaleString("en-CA"));
export const CHART_FONT = "Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif";

export const fmtTrigger = (t?: string | null) => {
  t = t || "manual";
  if (t.startsWith("schedule:")) return `scheduled · ${t.slice(9)}`;
  if (t.startsWith("adhoc:")) return `run now · ${t.slice(6)}`;
  return ({ adhoc: "run now", upload: "after upload", manual: "manual" } as Record<string, string>)[t] || t;
};

// Plain-language name for an item key ("ORPHAN:bank:B900086#1" -> "Bank deposit B900086").
const ORPHAN_KIND: Record<string, string> = { bank: "Bank deposit", processor: "Processor record", proc: "Processor record", gl: "Ledger entry", donation: "Gift" };
export function itemName(key: string): string {
  const o = key.match(/^ORPHAN:(\w+):([^#]+)/);
  if (o) return `${ORPHAN_KIND[o[1]] || o[1]} ${o[2]}`;
  if (key.startsWith("BATCH:")) return `Batch deposit ${key.slice(6)}`;
  if (key.startsWith("PAYOUT:")) return `Payout ${key.slice(7)}`;
  return key.replace(/^REF:/, "");
}

export const AI_NAME: Record<string, string> = {
  auto: "Automatic", offline: "Built-in helper (offline, fixed rules)", claude_session: "Claude (this computer's Claude session)", anthropic: "Claude API",
  bedrock: "Claude on Amazon Bedrock", local: "Local open-source model", openai_compatible: "OpenAI-compatible server",
};

// Where a gift came from - one badge per channel, so stock, card, cheque or transfer is visible at a glance.
export const CHANNEL: Record<string, { label: string; color: string; icon: any }> = {
  "Fundraise Up": { label: "Fundraise Up", color: "#2a78d6", icon: CreditCard },
  "CanadaHelps": { label: "CanadaHelps", color: "#0d9488", icon: HandHeart },
  "PAD": { label: "Monthly debit", color: "#6250d6", icon: Repeat2 },
  "Cheque": { label: "Cheque", color: "#8a6a3b", icon: FileText },
  "E-transfer": { label: "E-transfer", color: "#eb6834", icon: ArrowLeftRight },
  "Wire": { label: "Wire transfer", color: "#c2410c", icon: Landmark },
  "Wire transfer": { label: "Wire transfer", color: "#c2410c", icon: Landmark },
  "EFT": { label: "Wire transfer", color: "#c2410c", icon: Landmark },
  "Stock": { label: "Stock", color: "#7c3aed", icon: TrendingUp },
};
