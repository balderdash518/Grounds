// Types for the backend's JSON and small helpers. Every call goes through /api (see app/api/[...path]).

export type Level = "low" | "medium" | "high";

export interface Factor {
  feature: string;
  label: string;
  value: number;
  contribution: number;
  direction: "up" | "down";
}

export interface Typology {
  label: string;
  probabilities: Record<string, number>;
}

export interface Prediction {
  prediction_id: string;
  account_id: string;
  week?: number;
  week_ending: string;
  window_start?: string;
  risk_probability: number;
  risk_level: Level;
  thresholds?: Record<string, number>;
  typology: Typology;
  top_factors: Factor[];
  summary: Record<string, number>;
  model_version: string;
  agent?: { outcome: string; case_id?: string; status?: string; run_id?: string };
}

export interface Citation {
  n: number;
  chunk_id: string;
  file: string;
  doc_title: string;
  section: string;
  page: number;
  quote: string;
  rects: { x: number; y: number; w: number; h: number }[];
  verified: boolean;
}

export interface Answer {
  answer_id?: string;
  question: string;
  process: { searched: string; retrieved: number; top_score: number };
  not_covered: boolean;
  sentences: { text: string; cites: number[] }[];
  citations: Citation[];
  message: string | null;
  verification?: { rejected_citations: number; kept_citations: number };
  seconds: number;
}

export interface Step {
  n: number;
  title: string;
  tool: string;
  status: "running" | "done";
  summary?: string;
  decided?: string;
}

export interface Case {
  _id: string;
  account_id: string;
  week_ending: string;
  review_week: { start: string; end: string } | null;
  status: string;
  prediction: Prediction & { thresholds: Record<string, number> };
  facts: Record<string, unknown>;
  grounds: Record<string, { text: string; cites: number[] }>;
  citations: Citation[];
  removed_citations?: { part: string; chunk_id: string; quote: string; reason: string }[];
  questions: { question: string; asked_by: string; answer: Answer; filed_at: string }[];
  summary: string;
  recommended_action: string;
  instruction?: string | null;
  run_id: string;
  agent_reply?: string;
  decision: null | { option: string; reason: string; note?: string; decided_by: string; decided_at: string };
  created_at: string;
}

export interface Run {
  _id: string;
  request: { account_id?: string; as_of?: string; instruction?: string; request?: string };
  outcome: string;
  case_id: string | null;
  reply: string;
  steps: Step[];
  prediction: (Prediction & { thresholds: Record<string, number> }) | null;
  tool_calls: number;
  llm_calls: { purpose: string; provider: string; model: string; seconds: number }[];
  seconds: number;
  created_at: string;
}

export interface Activity {
  account_id: string;
  start: string;
  end: string;
  review_start: string;
  threshold: number;
  near_low: number;
  transactions: {
    tx_id: number;
    ts: string;
    direction: "in" | "out";
    amount: number;
    type: string;
    counterparty: string;
    near_threshold: boolean;
    new_payee: boolean;
    in_review_week: boolean;
  }[];
}

export interface Doc {
  file: string;
  title: string;
  short: string;
  publisher: string;
  url: string;
  pages: number | null;
  chunks: number;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init || {};
  const res = await fetch(`/api${path}`, {
    ...rest,
    headers: { "content-type": "application/json", ...(rest.headers || {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const b = await res.json();
      msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail ?? b);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

// ---- formatting -------------------------------------------------------------------------------------
const AUD = new Intl.NumberFormat("en-AU", { style: "currency", currency: "AUD", maximumFractionDigits: 0 });
export const money = (v: unknown) => (typeof v === "number" ? AUD.format(v).replace("A$", "$") : "–");

export function day(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }) {
  if (!iso) return "–";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString("en-AU", opts);
}

export function dateTime(iso: string | null | undefined) {
  if (!iso) return "–";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return `${d.toLocaleDateString("en-AU", { day: "numeric", month: "short" })} at ${d.toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
}

export const pct = (v: number) => v.toFixed(2);
export const levelClass = (l: string) => (l === "high" ? "r-high" : l === "medium" ? "r-med" : "r-low");
export const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);

export function pattern(label: string | undefined) {
  if (!label) return "–";
  return { structuring: "Structuring", layering: "Layering", integration: "Integration", none: "None clear" }[label.toLowerCase()] ?? cap(label);
}

export const STATUS: Record<string, { dot: string; label: string }> = {
  awaiting_decision: { dot: "wait", label: "Awaiting your decision" },
  needs_review: { dot: "esc", label: "Needs review: guardrail checks failed" },
  escalated: { dot: "esc", label: "Escalated for SMR review" },
  info_requested: { dot: "new", label: "Information requested" },
  closed: { dot: "", label: "Closed" },
};

export const OUTCOME: Record<string, string> = {
  case_drafted: "Case drafted",
  stopped_low_risk: "Stopped early",
  no_case: "No case drafted",
  error: "Run failed",
  not_run: "Not run",
};
