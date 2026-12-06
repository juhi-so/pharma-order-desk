export type Decision = "accept" | "partial" | "ask" | "hold" | "needs_approval";

export interface Customer {
  customer_id: string;
  name: string;
  city: string;
  language: string;
  credit_limit: number;
  outstanding: number;
  max_days_overdue: number;
  licence_expiry: string;
}

export interface SampleOrder {
  order_id: string;
  customer_id: string;
  customer: string;
  channel: "text" | "voice" | "photo";
  language: string;
  preview: string;
  note?: string;
  has_media: boolean;
}

export interface Learned {
  customer_id: string;
  customer: string;
  short_form: string;
  sku: string;
  brand: string;
  by?: string;
  learned_at?: string;
}

export interface Meta {
  sie: { live: boolean; last_error: string | null };
  customers: Customer[];
  orders: SampleOrder[];
  learned: Learned[];
  pending_approvals: number;
}

export interface Alt {
  sku: string;
  brand: string;
  score: number;
}

export interface Substitute {
  sku: string;
  brand: string;
  generic: string;
  strength: string;
  pack_differs: boolean;
  answer: "yes" | "no" | null;
  allocation: { status: string; filled: number; short: number; reason: string };
}

export interface Reorder {
  date: string;
  answer: "yes" | "no" | null;
  items: { sku: string; brand: string; qty: number }[];
}

export interface Line {
  query: string;
  key: string;
  substitute?: Substitute | null;
  from_history?: boolean;
  qty: number | null;
  qty_missing: boolean;
  match: {
    sku: string | null;
    brand: string | null;
    confidence: number;
    status: "matched" | "ask" | "no_match";
    via?: string;
    alternatives: Alt[];
    plausible?: Alt[];
  };
  allocation: null | { status: string; filled: number; short: number; reason: string };
}

export interface Guard {
  model_verdict: string;
  model_source: string;
  unsafe_score: number | null;
  policy_problems: string[];
  passed: boolean;
}

export interface Result {
  order_id: string;
  customer_id: string;
  customer: string;
  language: string;
  channel: string;
  input_text: string;
  input_source: string;
  lines: Line[];
  decision: Decision;
  reasons: string[];
  order_value: number;
  requires_human_approval: boolean;
  reply: string;
  guard: Guard;
  sie_live: boolean;
  reorder?: Reorder | null;
}

export interface RunPayload {
  run_id: string;
  result: Result;
  json: unknown;
}

export interface Turn {
  who: "buyer" | "agent";
  text: string;
  meta: { channel?: string; source?: string; guard?: Guard | null; decision?: Decision };
}

export interface ConvPayload {
  conversation_id: string;
  open: boolean;
  result: Result;
  json: unknown;
  turns: Turn[];
}

export interface Approval {
  order_id: string;
  customer_id: string;
  customer: string;
  decision: Decision;
  value: number;
  status: "pending" | "approved" | "rejected";
  decided_at: string | null;
  reply: string;
  language: string;
  channel: string;
  reasons: string[];
  fulfilment: Fulfilment | null;
  lines: { query: string; qty: number | null; brand: string | null; fulfilment: string | null; filled: number | null }[];
}

export interface Fulfilment {
  delivery_on: string;
  delivery_reason: string;
  invoice_amount: number;
  due_on: string;
  message: string;
  approved_at: string;
  guard: { passed: boolean; model_source: string; policy_problems: string[] };
}

export interface Balance {
  customer_id: string; name: string; credit_limit: number; starting: number; invoiced: number; paid: number;
  outstanding: number; headroom: number; overdue_days: number; overdue_cleared: boolean;
}
export interface DueRow extends Balance { used_pct: number; action: string; tone: "ok" | "warn" | "bad"; language: string }
export interface Guarded { message: string; guard: { passed: boolean; model_source: string; policy_problems: string[] } }

export interface HistoryRow {
  id: number;
  when: string;
  order_id: string;
  customer_id: string;
  customer: string;
  channel: string;
  language: string;
  decision: Decision;
  value: number;
  open: number;
  approval: string | null;
  messages: number;
}

export interface HistoryList {
  total: number;
  by_decision: Record<string, number>;
  pending: number;
  rows: HistoryRow[];
}

export interface HistoryDetail {
  turns: { who: "buyer" | "agent"; text: string; channel: string | null; source: string | null; guard_passed: number | null }[];
  result: Result;
  json: unknown;
}

export interface Profile {
  customer: Customer;
  usual: { sku: string; brand: string; times: number; typical_qty: number; last: string }[];
  last_order: null | { date: string; items: { brand: string; qty: number }[] };
  learned: { short_form: string; brand: string }[];
}

export interface Rule {
  id: string;
  area: string;
  rule: string;
  who: "agent alone" | "buyer must confirm" | "owner must approve" | "never";
  source: string;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new Error("Cannot reach the API server. Is `npm run dev` running?");
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not json */
    }
    throw new Error(msg);
  }
  return res.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export type VoiceHeard = {
  intent: "order" | "payment" | "balance" | "approve";
  payment: { amount: number | null; mode: string } | null;
  status: "matched" | "ask" | "none" | "refused";
  transcript: string;
  source: string;
  body: string;
  note: string;
  customer: { customer_id: string; name: string; confidence: number } | null;
  alternatives: { customer_id: string; name: string; confidence: number }[];
};

export interface Digest {
  orders_handled: number; by_decision: Record<string, number>; waiting: { count: number; value: number };
  approved: number; invoiced: number; received: number;
  deliveries: { day: string; orders: { order_id: string; customer: string }[] }[];
  attention: { name: string; action: string; outstanding: number; overdue_days: number }[];
  unclear_names: { name: string; times: number }[];
}


export interface OrderLine {
  n: number; key: string; written: string; qty: number; sku: string | null; name: string | null; strength: string; pack: string;
  ships: number; unit_price: number; value: number; confidence: number | null; how: string;
  status: "ok" | "check" | "not_found" | "missing_qty" | "short" | "cannot_ship" | "replace_offer";
  note: string; options: { sku: string; name: string; score: number }[];
  replacement: null | { sku: string; name: string; strength: string; pack_differs: boolean; salt: string };
}
export type OrderStatus = "needs_check" | "on_hold" | "confirmed" | "rejected" | "cancelled";
export interface OrderView {
  order_id: string; status: OrderStatus; status_label: string; decision: Decision; customer_id: string; customer: string; city: string;
  channel: "text" | "voice" | "photo"; source_label: string; input_text: string; input_source: string; created_at: string;
  confirmed_at: string | null; confirmed_by: string | null; edits: number; lines: OrderLine[]; total: number; ready: boolean;
  open_count: number; reorder: null | { date: string; items: { brand: string; qty: number }[]; answer: "yes" | "no" | null };
  reasons: string[]; hold: { active: boolean; can_override: boolean };
  delivery_if_confirmed: null | { day: string; date: string; reason: string };
  balance: { outstanding: number; credit_limit: number; headroom: number; overdue_days: number };
  trust: { streak: number; after: number };
  chemist_message: { text: string; language: string; guard_passed: boolean; guard_source: string };
  fulfilment: null | Fulfilment; confirmation_text: string;
}
export interface OrderRow {
  order_id: string; customer_id: string; customer: string; channel: "text" | "voice" | "photo"; status: OrderStatus; status_label: string;
  decision: Decision; value: number; created_at: string; confirmed_by: string | null; edits: number; source_label: string;
  delivery_on: string | null; invoice_amount: number | null;
}
export interface AutopilotSettings { autopilot: boolean; after: number; max_value: number; streaks: Record<string, number> }
export interface CatalogueItem { sku: string; name: string; strength: string; pack: string; price: number; stock: number | null }
export interface DeliveryDay { day: string; label: string; orders: { order_id: string; customer: string; city: string; invoice_amount: number }[] }

export interface Overview {
  sample_note: string;
  kpis: { sales_30: number; sales_prev_30: number; change_pct: number | null; orders_30: number; stores_30: number; owed: number;
          overdue: number; confirmed_here: number; confirmed_here_value: number; waiting: number };
  monthly: { month: string; sales: number }[];
  top_medicines: { sku: string; name: string; sales: number; units: number }[];
  top_stores: { customer_id: string; name: string; city: string; sales: number }[];
  cities: { city: string; sales: number }[];
  low_stock: { sku: string; name: string; qty: number; cover_days: number | null; suggested_reorder: number }[];
  expiring: { sku: string; name: string; qty: number; batch: string; expiry: string; expiry_days: number }[];
  ageing: { label: string; amount: number }[];
  history_rows: number;
}

export interface ProductRow {
  sku: string; name: string; generic: string; strength: string; pack: string; schedule: string; mrp: number; price: number;
  stock: number; batch: string; expiry: string; expiry_days: number | null; cover_days: number | null; sold_30: number;
  flag: "OK" | "Running low" | "Expires soon"; aliases: string[];
}
export interface StoreRow {
  customer_id: string; name: string; city: string; language: string; licence_no: string; licence_expiry: string; licence_days: number;
  licence_ok: boolean; credit_limit: number; outstanding: number; used_pct: number; overdue_days: number; standing: string;
  tone: "ok" | "warn" | "bad"; last_order: string | null; orders_90: number; sales_90: number;
}
export interface InvoiceRow {
  invoice_no: string; order_id: string; customer_id: string; customer: string; issued_on: string; due_on: string;
  delivery_on: string; amount: number; paid: number; balance: number; status: "Paid" | "Part paid" | "Open" | "Overdue";
}

export const api = {
  products: () => req<ProductRow[]>("/api/books/products"),
  stores: () => req<StoreRow[]>("/api/books/stores"),
  invoices: () => req<InvoiceRow[]>("/api/books/invoices"),
  overview: () => req<Overview>("/api/overview"),
  catalogue: () => req<CatalogueItem[]>("/api/catalogue"),
  newOrder: (fd: FormData) => req<OrderView>("/api/orders", { method: "POST", body: fd }),
  orders: (status: string[] = []) => req<{ rows: OrderRow[]; autopilot: AutopilotSettings }>(`/api/orders?status=${status.join(",")}`),
  order: (id: string) => req<OrderView>(`/api/orders/${id}`),
  editOrder: (id: string, body: { action: string; key?: string; sku?: string; qty?: number }) =>
    req<OrderView>(`/api/orders/${id}/edit`, json(body)),
  confirmOrder: (id: string, override = false) => req<OrderView>(`/api/orders/${id}/confirm`, json({ override })),
  rejectOrder: (id: string) => req<OrderView>(`/api/orders/${id}/reject`, { method: "POST" }),
  cancelOrder: (id: string) => req<OrderView>(`/api/orders/${id}/cancel`, { method: "POST" }),
  clearOrders: () => req<{ ok: boolean }>("/api/orders", { method: "DELETE" }),
  autopilot: () => req<AutopilotSettings>("/api/autopilot"),
  setAutopilot: (body: { on?: boolean; after?: number; max_value?: number; reset?: boolean }) =>
    req<AutopilotSettings>("/api/autopilot", json(body)),
  deliveries: () => req<DeliveryDay[]>("/api/deliveries"),
  meta: () => req<Meta>("/api/meta"),
  process: (fd: FormData) => req<RunPayload>("/api/process", { method: "POST", body: fd }),
  learn: (runId: string, query: string, sku: string) => req<RunPayload>(`/api/runs/${runId}/learn`, json({ query, sku })),
  startChat: (body: { order_id?: string; customer_id?: string; raw?: string; source?: string }) =>
    req<ConvPayload>("/api/conversations", json(body)),
  voice: (fd: FormData) => req<VoiceHeard>("/api/voice", { method: "POST", body: fd }),
  reply: (id: string, text: string) => req<ConvPayload>(`/api/conversations/${id}/reply`, json({ text })),
  enqueue: (body: { run_id?: string; conversation_id?: string }) => req<{ ok: boolean }>("/api/approvals", json(body)),
  approvals: () => req<Approval[]>("/api/approvals"),
  decide: (orderId: string, status: "approved" | "rejected") =>
    req<{ ok: boolean } & Partial<Fulfilment>>(`/api/approvals/${orderId}/decision`, json({ status })),
  digest: () => req<Digest>("/api/digest"),
  dues: () => req<{ rows: DueRow[] }>("/api/dues"),
  ledger: (id: string) => req<{ balance: Balance; payments: { id: number; amount: number; mode: string; paid_on: string; note: string }[];
    invoices: { order_id: string; amount: number; issued_on: string; due_on: string; delivery_on: string }[] }>(`/api/customers/${id}/ledger`),
  pay: (body: { customer_id: string; amount: number; mode?: string; note?: string }) =>
    req<{ balance: Balance } & Guarded>("/api/payments", json(body)),
  reminder: (id: string) => req<Guarded & { balance: Balance }>(`/api/customers/${id}/reminder`, { method: "POST" }),
  resetLedger: () => req<{ ok: boolean }>("/api/ledger", { method: "DELETE" }),
  history: (customerId = "", decisions: string[] = []) =>
    req<HistoryList>(`/api/history?customer_id=${encodeURIComponent(customerId)}&decision=${decisions.join(",")}`),
  historyDetail: (id: number) => req<HistoryDetail>(`/api/history/${id}`),
  profile: (customerId: string) => req<Profile>(`/api/customers/${customerId}/profile`),
  clearHistory: () => req<{ ok: boolean }>("/api/history", { method: "DELETE" }),
  rulebook: () => req<{ rules: Rule[]; thresholds: Record<string, any> }>("/api/rulebook"),
  forgetLearned: () => req<{ ok: boolean }>("/api/learned", { method: "DELETE" }),
};

export const DECISION: Record<Decision, { label: string; tone: string; hint: string }> = {
  accept: { label: "Accept", tone: "green", hint: "All lines matched and every rule passed." },
  partial: { label: "Partly fill", tone: "amber", hint: "Some lines are short on stock or held." },
  ask: { label: "Ask the buyer", tone: "blue", hint: "Something was unclear, so the agent asks instead of guessing." },
  hold: { label: "Hold (rule)", tone: "red", hint: "A credit or licence rule stops this order." },
  needs_approval: { label: "Priority review", tone: "orange", hint: "High value, an unusual quantity, or a possible duplicate: look closely before approving." },
};

export const inr = (n: number) =>
  "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });

export const fmtDay = (iso: string | null | undefined) =>
  iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short" }) : "—";
