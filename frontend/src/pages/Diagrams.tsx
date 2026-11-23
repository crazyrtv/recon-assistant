import { useEffect, useRef, useState } from "react";
import {
  BadgeCheck, Bell, Bot, BrainCircuit, Building2, CalendarClock, Cloud, Cpu, Database, FileCheck2, FileSpreadsheet, FileText, Gift, Globe, GraduationCap,
  HardDrive, Inbox, KeyRound, Layers, Lock, Network, Pause, Play, Plug, Radio, RotateCcw, ScanSearch, Server, Settings2, ShieldCheck, Signature,
  Sparkles, UserCheck, Users, Workflow, AlertTriangle, CreditCard, BookOpen,
} from "lucide-react";
import Motion, { MSpec, duration, sceneAt } from "../components/Motion";
import { useIsDark } from "../theme-mode";
import { PageHeader, Seg } from "../components/ui";

const B = "#006bd9", G = "#1baf7a", O = "#eb6834", V = "#6250d6", Y = "#c98500", R = "#d03b3b", K = "#52514e";

export const FLOW: MSpec = {
  title: "A day with the Reconciliation Assistant", subtitle: "From dropping the files to a signed-off audit report - the rules check everything, a person decides.",
  width: 1280, height: 720,
  nodes: [
    { id: "f1", x: 30, y: 96, w: 190, h: 52, title: "Fundraise Up gifts", sub: "gifts_0930.xlsx", icon: Gift, color: B, kind: "file" },
    { id: "f2", x: 30, y: 160, w: 190, h: 52, title: "Stripe · CanadaHelps", sub: "PAD · processor.csv", icon: CreditCard, color: O, kind: "file" },
    { id: "f3", x: 30, y: 224, w: 190, h: 52, title: "Bank statement", sub: "bank.csv", icon: Building2, color: G, kind: "file" },
    { id: "f4", x: 30, y: 288, w: 190, h: 52, title: "General ledger", sub: "gl.xlsx", icon: BookOpen, color: V, kind: "file" },
    { id: "clock", x: 290, y: 80, w: 180, h: 62, title: "Every day 06:00", sub: "or 'Run now' any time", icon: CalendarClock, color: Y },
    { id: "inbox", x: 290, y: 190, w: 180, h: 70, title: "OneDrive / upload", sub: "the day's exports", icon: Inbox, color: B },
    { id: "imp", x: 530, y: 190, w: 190, h: 70, title: "Import & check", sub: "originals kept, no double counting", icon: FileCheck2, color: B },
    { id: "eng", x: 780, y: 190, w: 200, h: 78, title: "Match & explain", sub: "gift → processor → bank → GL", icon: ScanSearch, color: B },
    { id: "ai", x: 780, y: 360, w: 200, h: 64, title: "AI assist", sub: "only where rules can't decide", icon: Sparkles, color: V },
    { id: "bulk", x: 1050, y: 96, w: 200, h: 62, title: "Approve in one click", sub: "matched, every check passed", icon: BadgeCheck, color: G },
    { id: "sign", x: 1050, y: 200, w: 200, h: 62, title: "Sign off", sub: "matched - needs a second look", icon: Signature, color: B },
    { id: "exc", x: 1050, y: 304, w: 200, h: 62, title: "Investigate", sub: "problems, + money on its way", icon: AlertTriangle, color: O },
    { id: "team", x: 1050, y: 452, w: 200, h: 86, title: "You decide", sub: "confirm, correct or send back", icon: UserCheck, color: B },
    { id: "teach", x: 780, y: 470, w: 200, h: 62, title: "Teach once", sub: "a normal pattern becomes a rule", icon: GraduationCap, color: V },
    { id: "mgr", x: 530, y: 470, w: 190, h: 62, title: "Rule applied", sub: "versioned · undo any time", icon: ShieldCheck, color: Y },
    { id: "rep", x: 290, y: 452, w: 180, h: 86, title: "Audit report", sub: "every bank dollar explained", icon: FileText, color: G },
  ],
  edges: [
    { id: "e1", from: "f1", to: "inbox" }, { id: "e2", from: "f2", to: "inbox" }, { id: "e3", from: "f3", to: "inbox" }, { id: "e4", from: "f4", to: "inbox" },
    { id: "ec", from: "clock", to: "inbox", fromSide: "b", toSide: "t" }, { id: "ei", from: "inbox", to: "imp" }, { id: "ee", from: "imp", to: "eng" },
    { id: "eb", from: "eng", to: "bulk" }, { id: "es", from: "eng", to: "sign" }, { id: "ex", from: "eng", to: "exc" },
    { id: "ea", from: "eng", to: "ai", fromSide: "b", toSide: "t" }, { id: "eax", from: "ai", to: "exc" },
    { id: "tb", from: "bulk", to: "team", via: [[1270, 127], [1270, 495]], fromSide: "r", toSide: "r" }, { id: "ts", from: "sign", to: "team", via: [[1262, 231], [1262, 480]], fromSide: "r", toSide: "r" },
    { id: "tx", from: "exc", to: "team", fromSide: "b", toSide: "t" },
    { id: "tt", from: "team", to: "teach" }, { id: "tm", from: "teach", to: "mgr" }, { id: "mr", from: "mgr", to: "rep" },
    { id: "me", from: "mgr", to: "eng", via: [[625, 330], [880, 330]], fromSide: "t", toSide: "b", dashed: true, color: Y },
  ],
  scenes: [
    { t0: 0, t1: 4, title: "Drop the day's files", text: "Exports from the donor system, Stripe / CanadaHelps, the bank and the ledger - dropped on the page or picked up from the OneDrive folder.",
      on: ["f1", "f2", "f3", "f4", "inbox"], packets: [{ edge: "e1", label: "gifts.xlsx" }, { edge: "e2", label: "stripe.csv", delay: 0.4 }, { edge: "e3", label: "bank.csv", delay: 0.8 }, { edge: "e4", label: "gl.xlsx", delay: 1.2 }] },
    { t0: 4, t1: 7.5, title: "06:00 - the daily run starts", text: "It runs by itself every morning. Press 'Run now' any time - after dropping new files, for example.",
      on: ["clock", "inbox"], packets: [{ edge: "ec", label: "06:00", color: Y, dur: 1.2 }], badges: { clock: "Next: tomorrow 06:00" } },
    { t0: 7.5, t1: 11.5, title: "Import & check", text: "Every original row is kept with its file and row number. Re-sent or overlapping files never double count; corrected rows replace old ones.",
      on: ["inbox", "imp"], packets: [{ edge: "ei", label: "3,004 rows" }, { edge: "ei", label: "4 files", delay: 1 }],
      badges: { imp: (p) => `${Math.round(3004 * Math.min(1, p * 1.5)).toLocaleString()} new · 27 already seen · 2 updated` } },
    { t0: 11.5, t1: 16, title: "Match & explain", text: "Rules link each gift to its payment, its bank deposit and its ledger entry - and write down why, in plain words.",
      on: ["imp", "eng"], packets: [{ edge: "ee", label: "match" }, { edge: "ee", delay: 0.8 }, { edge: "ee", delay: 1.4 }],
      meter: { eng: 0.98 }, badges: { eng: "Confidence High · fee 3% · 1 day to bank" } },
    { t0: 16, t1: 20, title: "Sort the work", text: "Matches that passed every check can be approved in one click; $500+ ones get a second look; problems - and money still on its way - go to Investigate.",
      on: ["eng", "bulk", "sign", "exc"], packets: [{ edge: "eb", label: "2,521", color: G }, { edge: "es", label: "439", delay: 0.4 }, { edge: "ex", label: "81", color: O, delay: 0.8 }],
      badges: { bulk: "2,521 items", sign: "439 items", exc: "81 items · $41k" } },
    { t0: 20, t1: 23.5, title: "AI helps only where the rules can't", text: "Bank says 'BOB LINDGREN', two Lindgren donors gave $138.50. AI suggests Robert - a person confirms.",
      on: ["eng", "ai", "exc"], packets: [{ edge: "ea", label: "BOB → ?", color: V }, { edge: "eax", label: "Robert?", color: V, delay: 1.2 }],
      badges: { ai: "Suggestion only - never auto-applied" } },
    { t0: 23.5, t1: 28, title: "You decide", text: "Open an item: the trace, what is wrong and what to do. Confirm, correct or send back - who decided what, when and why is recorded.",
      on: ["bulk", "sign", "exc", "team"], packets: [{ edge: "tb", color: G, dur: 1.6 }, { edge: "ts", delay: 0.3, dur: 1.6 }, { edge: "tx", color: O, delay: 0.6 }],
      badges: { team: "42 done today" } },
    { t0: 28, t1: 32, title: "Teach once - the rules learn", text: "Tick 'Teach' on 'Stripe weekend payouts take 5 days': the rule is applied at once and similar items fix themselves. Undo any time.",
      on: ["team", "teach", "mgr", "eng"], packets: [{ edge: "tt", label: "teach", color: V }, { edge: "tm", label: "new rule", color: V, delay: 1 }, { edge: "me", label: "v2", color: Y, delay: 2.2, dur: 1.2 }],
      badges: { mgr: "4 similar items fixed ✓" } },
    { t0: 32, t1: 36, title: "The audit report", text: "Every bank dollar explained, every decision and rule change recorded, the tamper-proof trail - ready to sign.",
      on: ["mgr", "rep"], packets: [{ edge: "mr", label: "report", color: G }], badges: { rep: "$0.00 unexplained ✓" } },
  ],
};

export const AWS: MSpec = {
  title: "Reference architecture on AWS", subtitle: "Event-driven, serverless, provider-neutral AI. Every '+' is an extension point.",
  width: 1280, height: 720,
  nodes: [
    { id: "gS", x: 16, y: 74, w: 200, h: 540, title: "Sources & people", color: K, kind: "group" },
    { id: "gE", x: 228, y: 74, w: 200, h: 172, title: "Edge & identity", color: B, kind: "group" },
    { id: "gI", x: 228, y: 258, w: 200, h: 356, title: "Ingest", color: O, kind: "group" },
    { id: "gO", x: 440, y: 74, w: 412, h: 540, title: "Orchestrate & reconcile", color: B, kind: "group" },
    { id: "gD", x: 864, y: 74, w: 400, h: 540, title: "Data, AI, rules & events", color: V, kind: "group" },

    { id: "user", x: 28, y: 100, w: 176, h: 50, title: "Finance team", sub: "browser", icon: Users, color: B },
    { id: "fu", x: 28, y: 280, w: 176, h: 46, title: "Fundraise Up / RE", sub: "API · export", icon: Gift, color: B },
    { id: "pr", x: 28, y: 336, w: 176, h: 46, title: "Stripe · CanadaHelps", sub: "API · webhooks", icon: CreditCard, color: O },
    { id: "bk", x: 28, y: 392, w: 176, h: 46, title: "Bank", sub: "SFTP · CSV", icon: Building2, color: G },
    { id: "glx", x: 28, y: 448, w: 176, h: 46, title: "General ledger", sub: "ERP export", icon: BookOpen, color: V },
    { id: "sp", x: 28, y: 504, w: 176, h: 46, title: "SharePoint / OneDrive", sub: "staff drop folder", icon: FileSpreadsheet, color: K },

    { id: "cf", x: 240, y: 100, w: 176, h: 50, title: "CloudFront + S3", sub: "web app", icon: Globe, color: B },
    { id: "cog", x: 240, y: 170, w: 176, h: 50, title: "Cognito", sub: "SSO via Entra ID", icon: KeyRound, color: B },
    { id: "conn", x: 240, y: 300, w: 176, h: 58, title: "Connector Lambdas", sub: "one per source", icon: Plug, color: O, plug: true },
    { id: "raw", x: 240, y: 400, w: 176, h: 58, title: "S3 raw exports", sub: "Object Lock · versioned", icon: HardDrive, color: O },
    { id: "rule", x: 240, y: 500, w: 176, h: 58, title: "EventBridge rule", sub: "on new file", icon: Radio, color: O },

    { id: "apigw", x: 452, y: 100, w: 186, h: 50, title: "API Gateway + WAF", sub: "REST API", icon: Network, color: B },
    { id: "api", x: 652, y: 100, w: 186, h: 50, title: "API service", sub: "Lambda or Fargate", icon: Server, color: B },
    { id: "sched", x: 452, y: 500, w: 186, h: 58, title: "Scheduler", sub: "EventBridge · daily 06:00", icon: CalendarClock, color: Y },
    { id: "sfn", x: 652, y: 180, w: 186, h: 230, title: "Step Functions", sub: "reconcile workflow", icon: Workflow, color: B, plug: true,
      steps: ["Import & fingerprint", "Match (Fargate)", "Classify & score", "AI assist (Map)", "Persist results", "Digest & notify"] },
    { id: "learn", x: 652, y: 500, w: 186, h: 58, title: "Learner Lambda", sub: "calibrate · propose rules", icon: GraduationCap, color: V },

    { id: "db", x: 876, y: 100, w: 182, h: 50, title: "Aurora PostgreSQL", sub: "items · decisions", icon: Database, color: V },
    { id: "lake", x: 1070, y: 100, w: 182, h: 50, title: "S3 results + Athena", sub: "history · QuickSight", icon: Layers, color: V },
    { id: "aigw", x: 876, y: 200, w: 182, h: 58, title: "AI gateway", sub: "one interface, any model", icon: Bot, color: V, plug: true },
    { id: "bed", x: 1070, y: 180, w: 182, h: 44, title: "Amazon Bedrock", sub: "Claude & others", icon: Cpu, color: V },
    { id: "anth", x: 1070, y: 232, w: 182, h: 44, title: "Anthropic API", sub: "direct", icon: Sparkles, color: V },
    { id: "oth", x: 1070, y: 284, w: 182, h: 44, title: "Llama / other LLM", sub: "self-hosted", icon: Plug, color: V, plug: true },
    { id: "bus", x: 876, y: 350, w: 182, h: 58, title: "EventBridge bus", sub: "run · decision · rule events", icon: Radio, color: Y, plug: true },
    { id: "cfg", x: 876, y: 500, w: 182, h: 58, title: "AWS AppConfig", sub: "versioned · rollback", icon: Settings2, color: Y, plug: true },
    { id: "notif", x: 1070, y: 350, w: 182, h: 58, title: "SNS / SES / Teams", sub: "'81 items to review'", icon: Bell, color: G },
    { id: "audit", x: 1070, y: 430, w: 182, h: 58, title: "Audit log", sub: "write-once + hash chain", icon: Lock, color: K },
    { id: "ops", x: 1070, y: 510, w: 182, h: 58, title: "Security & ops", sub: "IAM · KMS · CloudWatch", icon: ShieldCheck, color: K },
  ],
  edges: [
    { id: "u1", from: "user", to: "cf" }, { id: "u2", from: "cf", to: "cog", fromSide: "b", toSide: "t" }, { id: "u3", from: "cf", to: "apigw" },
    { id: "u4", from: "apigw", to: "api" }, { id: "u5", from: "api", to: "db" },
    { id: "s1", from: "fu", to: "conn" }, { id: "s2", from: "pr", to: "conn" }, { id: "s3", from: "bk", to: "conn", via: [[222, 415], [222, 340]] },
    { id: "s4", from: "glx", to: "raw", via: [[222, 471], [222, 440]] }, { id: "s5", from: "sp", to: "raw", via: [[226, 527], [226, 445]] },
    { id: "s6", from: "conn", to: "raw", fromSide: "b", toSide: "t" }, { id: "s7", from: "raw", to: "rule", fromSide: "b", toSide: "t" },
    { id: "s8", from: "rule", to: "sfn", via: [[434, 529], [434, 460], [745, 460]], fromSide: "r", toSide: "b" },
    { id: "c1", from: "sched", to: "sfn", via: [[545, 470], [720, 470]], fromSide: "t", toSide: "b" },
    { id: "w1", from: "sfn", to: "raw", via: [[600, 230], [600, 429]], fromSide: "l", toSide: "r" },
    { id: "w2", from: "sfn", to: "aigw", fromSide: "r", toSide: "l", via: [[856, 287], [856, 229]] },
    { id: "a1", from: "aigw", to: "bed" }, { id: "a2", from: "aigw", to: "anth" }, { id: "a3", from: "aigw", to: "oth" },
    { id: "w3", from: "sfn", to: "db", via: [[862, 230], [862, 125]], fromSide: "r", toSide: "l" }, { id: "w4", from: "db", to: "lake" },
    { id: "w5", from: "sfn", to: "bus", via: [[858, 380]], fromSide: "r", toSide: "l" }, { id: "b1", from: "bus", to: "notif" }, { id: "b2", from: "bus", to: "audit", via: [[1064, 379], [1064, 459]] },
    { id: "d1", from: "api", to: "bus", via: [[848, 125], [848, 395]], fromSide: "r", toSide: "l" },
    { id: "l1", from: "bus", to: "learn", via: [[967, 470], [745, 470]], fromSide: "b", toSide: "t" }, { id: "l2", from: "learn", to: "cfg" },
    { id: "l3", from: "cfg", to: "sfn", via: [[967, 440], [800, 440]], fromSide: "t", toSide: "b", dashed: true, color: Y },
  ],
  scenes: [
    { t0: 0, t1: 4, title: "Sign in with Microsoft", text: "The web app is served from CloudFront. Cognito federates with WaterAid's Microsoft Entra ID, so staff use their usual login and groups.",
      on: ["user", "cf", "cog"], packets: [{ edge: "u1", label: "login" }, { edge: "u2", label: "Entra ID SSO", delay: 1 }] },
    { t0: 4, t1: 8.5, title: "Files arrive - from anywhere", text: "Connector Lambdas pull from APIs / SFTP; staff drop files in SharePoint. Originals land in S3 with Object Lock, unchangeable.",
      on: ["fu", "pr", "bk", "glx", "sp", "conn", "raw"], packets: [{ edge: "s1", label: "gifts" }, { edge: "s2", label: "payouts", delay: 0.4 }, { edge: "s3", label: "bank", delay: 0.8 },
        { edge: "s4", label: "GL", delay: 1.2 }, { edge: "s5", label: "xlsx", delay: 1.6 }, { edge: "s6", delay: 2.2 }] },
    { t0: 8.5, t1: 12, title: "An event - or the clock - starts the run", text: "A new file emits an EventBridge event. EventBridge Scheduler also fires daily at 06:00 (and any custom schedules).",
      on: ["raw", "rule", "sched", "sfn"], packets: [{ edge: "s7", label: "ObjectCreated" }, { edge: "s8", delay: 1, dur: 1.6 }, { edge: "c1", label: "06:00", color: Y, delay: 0.6, dur: 1.6 }] },
    { t0: 12, t1: 17, title: "Step Functions runs the reconciliation", text: "Import & fingerprint, match on Fargate, classify and score - each step retried, timed and logged. Add steps without touching the others.",
      on: ["sfn", "raw"], packets: [{ edge: "w1", label: "read", reverse: true }], step: { sfn: 2 } },
    { t0: 17, t1: 21, title: "AI only for the hard items - any provider", text: "Ambiguous items go through one AI gateway. Bedrock today; Anthropic or another model tomorrow - a config change, not a rewrite.",
      on: ["sfn", "aigw", "bed", "anth", "oth"], packets: [{ edge: "w2", label: "12 items", color: V }, { edge: "a1", color: V, delay: 1 }, { edge: "a2", color: V, delay: 1.3 }, { edge: "a3", color: V, delay: 1.6 }],
      step: { sfn: 3 } },
    { t0: 21, t1: 25, title: "Results stored, people told", text: "Items and decisions in Aurora; history in S3 for Athena / QuickSight. A 'run done' event notifies Teams or email and is written to the audit log.",
      on: ["sfn", "db", "lake", "bus", "notif", "audit"], packets: [{ edge: "w3", label: "3,041 items" }, { edge: "w4", delay: 0.8 }, { edge: "w5", label: "run.done", color: Y, delay: 0.4 },
        { edge: "b1", label: "Teams", color: G, delay: 1.4 }, { edge: "b2", color: K, delay: 1.6 }], step: { sfn: 5 } },
    { t0: 25, t1: 29, title: "Reviewers decide in the browser", text: "API Gateway → API service → Aurora. Each decision is also an event: case.decided - optimistic locking keeps two people from clashing.",
      on: ["user", "cf", "apigw", "api", "db", "bus"], packets: [{ edge: "u3", label: "decision" }, { edge: "u4", delay: 0.6 }, { edge: "u5", delay: 1.1 }, { edge: "d1", label: "case.decided", color: Y, delay: 1.6, dur: 1.6 }] },
    { t0: 29, t1: 33, title: "The learning loop, governed", text: "The Learner turns repeated 'teach' decisions into a proposal. Once a manager approves, AppConfig deploys rule set v2 with validation and instant rollback.",
      on: ["bus", "learn", "cfg", "sfn"], packets: [{ edge: "l1", label: "teach ×4", color: V }, { edge: "l2", label: "proposal", color: V, delay: 1.1 }, { edge: "l3", label: "rules v2", color: Y, delay: 2.1, dur: 1.4 }] },
    { t0: 33, t1: 37, title: "Built to extend", text: "+ add a connector  ·  + swap or add an AI model  ·  + subscribe to events  ·  + add a workflow step  ·  + change rules without a deploy.",
      on: ["conn", "aigw", "oth", "bus", "sfn", "cfg"], plugs: true },
  ],
};

export const PLAIN: MSpec = {
  title: "How it fits together - in plain words", subtitle: "Built around the Microsoft 365 tools WaterAid Canada already uses. No cloud jargon.",
  width: 1280, height: 720,
  nodes: [
    { id: "gS", x: 16, y: 74, w: 200, h: 290, title: "Where the data comes from", color: K, kind: "group" },
    { id: "gM", x: 228, y: 74, w: 224, h: 540, title: "Microsoft 365 (already in use)", color: B, kind: "group" },
    { id: "gA", x: 464, y: 74, w: 424, h: 540, title: "The Reconciliation Assistant", color: G, kind: "group" },
    { id: "gI", x: 900, y: 74, w: 364, h: 380, title: "AI helper - pick any one", color: V, kind: "group" },
    { id: "gH", x: 900, y: 466, w: 364, h: 148, title: "Where it runs", color: Y, kind: "group" },

    { id: "fu", x: 28, y: 98, w: 176, h: 56, title: "Donor system", sub: "Fundraise Up · Raiser's Edge", icon: Gift, color: B },
    { id: "pr", x: 28, y: 162, w: 176, h: 56, title: "Payment processors", sub: "Stripe · CanadaHelps · PAD", icon: CreditCard, color: O },
    { id: "bk", x: 28, y: 226, w: 176, h: 56, title: "Bank", sub: "daily statement", icon: Building2, color: G },
    { id: "gl", x: 28, y: 290, w: 176, h: 56, title: "Accounting ledger", sub: "journal export", icon: BookOpen, color: V },

    { id: "entra", x: 240, y: 100, w: 200, h: 58, title: "Sign in with Microsoft", sub: "Entra ID - same login, same groups", icon: KeyRound, color: B },
    { id: "sp", x: 240, y: 190, w: 200, h: 58, title: "Shared folder", sub: "SharePoint / OneDrive 'Exports'", icon: FileSpreadsheet, color: B },
    { id: "pa", x: 240, y: 280, w: 200, h: 58, title: "Power Automate", sub: "picks up new files each morning", icon: Workflow, color: B },
    { id: "teams", x: 240, y: 430, w: 200, h: 58, title: "Teams message", sub: "'81 items need a look'", icon: Bell, color: B },
    { id: "excel", x: 240, y: 520, w: 200, h: 58, title: "Excel & PDF report", sub: "saved to the close folder", icon: FileText, color: B },

    { id: "web", x: 476, y: 100, w: 196, h: 58, title: "Web app", sub: "what the team sees and clicks", icon: Globe, color: G },
    { id: "db", x: 684, y: 100, w: 192, h: 58, title: "Database", sub: "rows, items, decisions", icon: Database, color: G },
    { id: "timer", x: 476, y: 220, w: 196, h: 58, title: "Daily timer", sub: "06:00 - or 'Run now'", icon: CalendarClock, color: Y },
    { id: "engine", x: 684, y: 210, w: 192, h: 78, title: "Matching engine", sub: "links gift → payment → bank → ledger", icon: ScanSearch, color: G },
    { id: "rules", x: 684, y: 330, w: 192, h: 58, title: "Rule book", sub: "plain-language rules, versioned", icon: Settings2, color: Y },
    { id: "log", x: 476, y: 430, w: 196, h: 58, title: "Decision log", sub: "who, when, why - tamper-evident", icon: Lock, color: K },
    { id: "learn", x: 684, y: 430, w: 192, h: 58, title: "Learning", sub: "turns 'teach' into rule proposals", icon: GraduationCap, color: V },
    { id: "mgr", x: 684, y: 520, w: 192, h: 58, title: "Manager approves", sub: "nothing changes without sign-off", icon: ShieldCheck, color: Y },

    { id: "claude", x: 912, y: 100, w: 340, h: 54, title: "Claude (Anthropic)", sub: "strongest reasoning - cloud", icon: Sparkles, color: V },
    { id: "azure", x: 912, y: 164, w: 340, h: 54, title: "A model hosted in WaterAid's Microsoft Azure", sub: "keeps data in WaterAid's tenant", icon: Cloud, color: V },
    { id: "llama", x: 912, y: 228, w: 340, h: 54, title: "Open-source Llama on our own computer", sub: "via Ollama - private and free to run", icon: Cpu, color: V },
    { id: "off", x: 912, y: 292, w: 340, h: 54, title: "Built-in, no AI service", sub: "simple rules of thumb - works offline", icon: Bot, color: V },
    { id: "only", x: 912, y: 372, w: 340, h: 54, title: "Only for the items the rules can't settle", sub: "suggestions only - a person always decides", icon: UserCheck, color: K },

    { id: "host", x: 912, y: 492, w: 340, h: 54, title: "Azure App Service, a small server, or a laptop", sub: "same app everywhere - one command to start", icon: Server, color: Y },
    { id: "own", x: 912, y: 552, w: 340, h: 54, title: "Data stays where WaterAid chooses", sub: "no live system access, no card data", icon: ShieldCheck, color: Y },
  ],
  edges: [
    { id: "s1", from: "fu", to: "sp" }, { id: "s2", from: "pr", to: "sp" }, { id: "s3", from: "bk", to: "sp" }, { id: "s4", from: "gl", to: "sp" },
    { id: "m1", from: "entra", to: "web" }, { id: "m2", from: "sp", to: "pa", fromSide: "b", toSide: "t" },
    { id: "m3", from: "pa", to: "timer", via: [[458, 309], [458, 249]], fromSide: "r", toSide: "l" },
    { id: "a1", from: "timer", to: "engine" }, { id: "a2", from: "rules", to: "engine", fromSide: "t", toSide: "b" },
    { id: "a3", from: "engine", to: "db", fromSide: "t", toSide: "b" }, { id: "a4", from: "db", to: "web" },
    { id: "ai1", from: "engine", to: "claude", via: [[894, 249], [894, 127]], fromSide: "r", toSide: "l" }, { id: "ai2", from: "engine", to: "azure", via: [[894, 249], [894, 191]], fromSide: "r", toSide: "l" },
    { id: "ai3", from: "engine", to: "llama", via: [[894, 249], [894, 255]], fromSide: "r", toSide: "l" }, { id: "ai4", from: "engine", to: "off", via: [[894, 249], [894, 319]], fromSide: "r", toSide: "l" },
    { id: "n1", from: "web", to: "teams", via: [[574, 175], [458, 175], [458, 459]], fromSide: "b", toSide: "r" },
    { id: "d1", from: "web", to: "log", via: [[490, 175], [490, 420]], fromSide: "b", toSide: "t" },
    { id: "l1", from: "log", to: "learn" }, { id: "l2", from: "learn", to: "mgr", fromSide: "b", toSide: "t" },
    { id: "l3", from: "mgr", to: "rules", via: [[884, 549], [884, 359]], fromSide: "r", toSide: "r", dashed: true, color: Y },
    { id: "r1", from: "db", to: "excel", via: [[880, 129], [880, 610], [340, 610]], fromSide: "r", toSide: "b" },
  ],
  scenes: [
    { t0: 0, t1: 4, title: "Sign in the way you already do", text: "Staff open the web app and sign in with their Microsoft account. Their Entra ID group decides whether they review or approve.",
      on: ["entra", "web"], packets: [{ edge: "m1", label: "Microsoft login" }] },
    { t0: 4, t1: 8, title: "Save the day's exports to a shared folder", text: "Exports from the donor system, the processors, the bank and the ledger are saved to a SharePoint / OneDrive folder - nothing new to learn.",
      on: ["fu", "pr", "bk", "gl", "sp"], packets: [{ edge: "s1", label: "gifts" }, { edge: "s2", label: "payments", delay: 0.4 }, { edge: "s3", label: "bank", delay: 0.8 }, { edge: "s4", label: "ledger", delay: 1.2 }] },
    { t0: 8, t1: 12, title: "Every morning, Power Automate hands the files over", text: "A simple Power Automate flow sends new files to the assistant; the daily timer (06:00) or 'Run now' starts the check.",
      on: ["sp", "pa", "timer"], packets: [{ edge: "m2", label: "new files" }, { edge: "m3", label: "06:00", color: Y, delay: 1.2 }] },
    { t0: 12, t1: 16.5, title: "The matching engine follows the rule book", text: "It links each gift to its payment, its deposit and its ledger entry, writes down why, and stores everything in the database.",
      on: ["timer", "engine", "rules", "db"], packets: [{ edge: "a1", label: "check" }, { edge: "a2", label: "rules v1", color: Y, delay: 0.5 }, { edge: "a3", label: "3,041 items", delay: 1.4 }],
      meter: { engine: 0.97 } },
    { t0: 16.5, t1: 20.5, title: "AI only for the hard few - your choice of helper", text: "Items the rules cannot settle get a suggestion from Claude, a model in WaterAid's Azure, an open-source Llama on your own machine, or the built-in helper.",
      on: ["engine", "claude", "azure", "llama", "off", "only"], packets: [{ edge: "ai1", color: V, label: "12" }, { edge: "ai2", color: V, delay: 0.3 }, { edge: "ai3", color: V, delay: 0.6 }, { edge: "ai4", color: V, delay: 0.9 }] },
    { t0: 20.5, t1: 25, title: "The team gets a Teams message and decides", text: "'81 items need a look' arrives in Teams. Each person works their own list in the web app; every decision goes into the decision log.",
      on: ["db", "web", "teams", "log"], packets: [{ edge: "a4", label: "today's list" }, { edge: "n1", label: "Teams", delay: 0.7, dur: 1.6 }, { edge: "d1", label: "decision", color: K, delay: 1.6 }] },
    { t0: 25, t1: 29.5, title: "The rules learn - only with a manager's approval", text: "Repeated 'teach' decisions become a proposal; the manager sees the before / after and approves, creating rule book v2.",
      on: ["log", "learn", "mgr", "rules"], packets: [{ edge: "l1", label: "teach ×4", color: V }, { edge: "l2", label: "proposal", color: V, delay: 1 }, { edge: "l3", label: "v2", color: Y, delay: 2.1 }] },
    { t0: 29.5, t1: 33.5, title: "Reports land where finance already works", text: "The audit report (PDF) and the Excel evidence pack are saved to the close folder, ready for the Finance Manager and the auditors.",
      on: ["db", "excel"], packets: [{ edge: "r1", label: "report", color: G, dur: 2.2 }] },
    { t0: 33.5, t1: 37.5, title: "Runs anywhere, swaps anything", text: "Azure App Service, a small server or a laptop. Add a data source, change the AI helper or the notifications - the rest stays the same.",
      on: ["host", "own", "llama", "azure"], plugs: true },
  ],
};

function useClock(spec: MSpec, playing: boolean, speed: number) {
  const [t, setT] = useState(0);
  const last = useRef<number | null>(null);
  useEffect(() => {
    if (!playing) { last.current = null; return; }
    let raf = 0;
    const loop = (now: number) => {
      if (last.current !== null) setT((x) => (x + ((now - last.current!) / 1000) * speed) % duration(spec));
      last.current = now;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, spec]);
  return [t, setT] as const;
}

export default function Diagrams() {
  const [which, setWhich] = useState<"flow" | "plain" | "aws">("flow");
  const spec = which === "flow" ? FLOW : which === "plain" ? PLAIN : AWS;
  const dark = useIsDark();
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [t, setT] = useClock(spec, playing, speed);
  useEffect(() => setT(0), [which]);
  const si = sceneAt(spec, t);
  const base = which === "flow" ? "user-flow" : which === "plain" ? "architecture-plain" : "aws-architecture";
  // Recorded GIF/MP4 files are optional (left out of the shareable zip); offer downloads only when present.
  const [hasMedia, setHasMedia] = useState(false);
  useEffect(() => {
    fetch(`/media/${base}.mp4`, { method: "HEAD" }).then((r) => setHasMedia(r.ok && (r.headers.get("content-type") || "").startsWith("video"))).catch(() => setHasMedia(false));
  }, [base]);
  return (
    <div className="space-y-4">
      <PageHeader title="See it in motion" subtitle="Three short animations: a day for the team, how the pieces fit on WaterAid's Microsoft tools, and the same thing on AWS."
        actions={<>
          <Seg value={which} onChange={setWhich} options={[{ value: "flow", label: "User flow" }, { value: "plain", label: "Architecture (plain, Microsoft)" }, { value: "aws", label: "AWS architecture" }]} />
          {hasMedia && <a className="btn-outline" href={`/media/${base}.gif`} download>GIF</a>}
          {hasMedia && <a className="btn-outline" href={`/media/${base}.mp4`} download>MP4</a>}
        </>} />
      <div className="grid grid-cols-1 gap-4 2xl:grid-cols-4">
        <div className="card overflow-hidden 2xl:col-span-3">
          <Motion spec={spec} t={t} dark={dark} />
          <div className="flex items-center gap-3 border-t border-line px-4 py-2">
            <button className="btn-outline" onClick={() => setPlaying(!playing)}>{playing ? <Pause size={14} /> : <Play size={14} />}{playing ? "Pause" : "Play"}</button>
            <button className="btn-ghost" onClick={() => setT(0)}><RotateCcw size={14} /> Restart</button>
            <input type="range" min={0} max={duration(spec)} step={0.05} value={t} onChange={(e) => { setPlaying(false); setT(+e.target.value); }} className="flex-1" />
            <span className="num w-16 text-right text-xs text-ink2">{t.toFixed(1)}s / {duration(spec)}s</span>
            <select className="input py-1 text-xs" value={speed} onChange={(e) => setSpeed(+e.target.value)}>
              {[0.5, 0.75, 1, 1.5, 2].map((s) => <option key={s} value={s}>{s}×</option>)}
            </select>
          </div>
        </div>
        <div className="card p-3">
          <div className="label mb-2 px-1">Steps</div>
          <ol className="space-y-1">
            {spec.scenes.map((s, i) => (
              <li key={i}>
                <button onClick={() => setT(s.t0 + 0.01)} className={`w-full rounded-lg px-2 py-1.5 text-left text-sm ${i === si ? "bg-brand/10 font-semibold text-brand-dark" : "text-ink2 hover:bg-surface"}`}>
                  <span className="num mr-2 inline-grid h-5 w-5 place-items-center rounded-full bg-brand/10 text-[11px] font-semibold text-brand-dark">{i + 1}</span>{s.title}
                </button>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

/** Bare, fixed-size render used to record the GIF / MP4 frame by frame (?capture=flow|aws). */
export function DiagramCapture() {
  const p = new URLSearchParams(window.location.search);
  const spec = p.get("capture") === "aws" ? AWS : p.get("capture") === "plain" ? PLAIN : FLOW;
  const [t, setT] = useState(parseFloat(p.get("t") || "0"));
  useEffect(() => { (window as any).__setT = (x: number) => setT(x); (window as any).__duration = duration(spec); }, [spec]);
  return <div style={{ width: spec.width, height: spec.height }}><Motion spec={spec} t={t} dark={p.get("dark") === "1"} /></div>;
}
