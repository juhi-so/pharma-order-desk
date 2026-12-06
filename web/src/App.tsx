import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle, BookMarked, CheckCircle2, ClipboardList, Cpu, BarChart3, Boxes, FilePlus2, FileText, History as HistoryIcon, HandCoins, Loader2, Pill, Scale, Trash2, Truck,
} from "lucide-react";
import { api, type Meta, type OrderView } from "./api";
import NewOrder from "./pages/NewOrder";
import Orders from "./pages/Orders";
import OrderReview from "./pages/OrderReview";
import Deliveries from "./pages/Deliveries";
import Overview from "./pages/Overview";
import Catalogue from "./pages/Catalogue";
import Invoices from "./pages/Invoices";
import History from "./pages/History";
import Rules from "./pages/Rules";
import Dues from "./pages/Dues";

type Tab = "add" | "orders" | "deliveries" | "dues" | "invoices" | "catalogue" | "overview" | "history" | "rules";
type Toast = { id: number; msg: string; kind: "ok" | "err" };

const TABS: { id: Tab; label: string; icon: typeof Pill; title: string; sub: string }[] = [
  { id: "add", label: "Add an order", icon: FilePlus2, title: "Add an order",
    sub: "Enter an order the way it reached you: typed, a voice note, a photo, or spoken to the agent. You get a clean checklist to confirm." },
  { id: "orders", label: "Orders", icon: ClipboardList, title: "Orders",
    sub: "Every order with its status. Open one to check it and press Confirm. Autopilot settings are here too." },
  { id: "deliveries", label: "Deliveries", icon: Truck, title: "Deliveries by day",
    sub: "Confirmed orders, grouped by the day they will be delivered." },
  { id: "dues", label: "Payments & dues", icon: HandCoins, title: "Payments received and money owed",
    sub: "Who owes you what, record a payment, and draft a payment reminder." },
  { id: "invoices", label: "Invoices", icon: FileText, title: "Invoices",
    sub: "Every invoice raised when you confirmed an order: amount, due date, paid or not, and a printable copy." },
  { id: "catalogue", label: "Medicines & stores", icon: Boxes, title: "Medicines, stock and stores",
    sub: "Your catalogue with stock, batches and expiry, and every store with its credit limit, licence and standing." },
  { id: "overview", label: "Business overview", icon: BarChart3, title: "Business overview: sales, money owed and stock",
    sub: "How the business is doing: sales by month, best sellers, who owes you, and what is running low or close to expiry." },
  { id: "history", label: "Activity log", icon: HistoryIcon, title: "Activity log: everything the agent has read",
    sub: "Every order the agent read, what it understood, and what was decided. Nothing is deleted unless you clear it." },
  { id: "rules", label: "How it decides", icon: Scale, title: "How the agent decides",
    sub: "What the agent does on its own, what needs you, and what it never does." },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("add");
  const [review, setReview] = useState<{ id: string; initial?: OrderView } | null>(null);
  const [bump, setBump] = useState(0);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, msg, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4000);
  }, []);

  const refresh = useCallback(async () => {
    try {
      setBump((n) => n + 1);
      setMeta(await api.meta());
      setErr(null);
    } catch (e) {
      setErr((e as Error).message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Retry while the Python server is still starting up.
  useEffect(() => {
    if (!err) return;
    const t = setTimeout(refresh, 2000);
    return () => clearTimeout(t);
  }, [err, refresh]);

  const forget = async () => {
    if (!confirm("Forget every remembered short form? (demo reset)")) return;
    await api.forgetLearned();
    toast("Remembered short forms cleared");
    refresh();
  };

  const current = TABS.find((t) => t.id === tab)!;

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Pill size={20} /></div>
          <div>
            <div className="brand-name">Pharma Order Desk</div>
            <div className="brand-sub">Orders in, deliveries and payments out</div>
          </div>
        </div>

        <nav>
          {TABS.map((t) => (
            <button key={t.id} className={`nav ${tab === t.id ? "active" : ""}`} onClick={() => setTab(t.id)}>
              <t.icon size={18} />
              <span>{t.label}</span>
              {t.id === "orders" && meta && meta.pending_approvals > 0 && <span className="badge">{meta.pending_approvals}</span>}
            </button>
          ))}
        </nav>

        <div className="side-section">
          <div className="side-title"><Cpu size={14} /> Models</div>
          {meta ? (
            <div className={`sie ${meta.sie.live ? "live" : "off"}`}>
              <span className="dot" />
              {meta.sie.live ? "SIE live" : "SIE offline · local fallback"}
            </div>
          ) : <div className="muted small">…</div>}
          {meta?.sie.last_error && <div className="side-warn">{meta.sie.last_error}</div>}
        </div>

        <div className="side-section grow">
          <div className="side-title"><BookMarked size={14} /> Remembered short forms <span className="count">{meta?.learned.length ?? 0}</span></div>
          {meta && meta.learned.length > 0 ? (
            <>
              <ul className="learned">
                {meta.learned.map((l, i) => (
                  <li key={i} title={`${l.customer} · by ${l.by ?? "?"}`}>
                    <span className="mono">{l.short_form}</span> → {l.brand}
                    <div className="muted tiny">{l.customer}</div>
                  </li>
                ))}
              </ul>
              <button className="btn ghost sm" onClick={forget}><Trash2 size={14} /> Forget all (demo reset)</button>
            </>
          ) : (
            <div className="muted small">None yet. Confirm an unclear name and it is remembered for that chemist.</div>
          )}
        </div>
      </aside>

      <main className="main">
        <header className="page-head">
          <div>
            <h1>{current.title}</h1>
            <p>{current.sub}</p>
          </div>
        </header>

        {err && !meta ? (
          <div className="boot">
            <Loader2 className="spin" size={28} />
            <div>Connecting to the Python API…</div>
            <div className="muted small">{err}</div>
          </div>
        ) : !meta ? (
          <div className="boot"><Loader2 className="spin" size={28} /></div>
        ) : (
          <>
            {tab === "add" && <NewOrder meta={meta} onChange={refresh} toast={toast} onOpen={(id, initial) => setReview({ id, initial })} />}
            {tab === "orders" && <Orders meta={meta} refreshKey={bump} onChange={refresh} toast={toast} onOpen={(id) => setReview({ id })} />}
            {tab === "deliveries" && <Deliveries refreshKey={bump} toast={toast} onOpen={(id) => setReview({ id })} />}
            {tab === "invoices" && <Invoices refreshKey={bump} toast={toast} />}
            {tab === "catalogue" && <Catalogue refreshKey={bump} toast={toast} />}
            {tab === "overview" && <Overview refreshKey={bump} toast={toast} />}
            {tab === "history" && <History meta={meta} onChange={refresh} toast={toast} />}
            {tab === "dues" && <Dues onChange={refresh} toast={toast} />}
            {tab === "rules" && <Rules />}
          </>
        )}
      </main>

      {review && (
        <OrderReview orderId={review.id} initial={review.initial} toast={toast} onChanged={refresh}
          onClose={() => { setReview(null); refresh(); }} />
      )}

      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            {t.kind === "ok" ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />} {t.msg}
          </div>
        ))}
      </div>
    </div>
  );
}
