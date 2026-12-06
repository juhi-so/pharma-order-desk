import { useCallback, useEffect, useState } from "react";
import { BellRing, Check, HandCoins, RefreshCw, RotateCcw } from "lucide-react";
import { api, inr, type DueRow, type Guarded } from "../api";
import { Card, WhatsAppBubble } from "../components";

const MODES = ["UPI", "Cash", "Cheque", "Bank transfer"];

export default function Dues({ onChange, toast }: { onChange: () => void; toast: (m: string, k?: "ok" | "err") => void }) {
  const [rows, setRows] = useState<DueRow[]>([]);
  const [pick, setPick] = useState("");
  const [amount, setAmount] = useState("");
  const [mode, setMode] = useState("UPI");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<(Guarded & { title: string }) | null>(null);
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof api.ledger>> | null>(null);

  const load = useCallback(async () => {
    try {
      const r = (await api.dues()).rows;
      setRows(r);
      setPick((p) => p || r[0]?.customer_id || "");
    } catch (e) {
      toast((e as Error).message, "err");
    }
  }, [toast]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (pick) api.ledger(pick).then(setDetail).catch(() => setDetail(null)); }, [pick, rows]);

  const record = async () => {
    const n = Number(amount.replace(/,/g, ""));
    if (!pick || !(n > 0)) { toast("Enter an amount more than zero", "err"); return; }
    try {
      const r = await api.pay({ customer_id: pick, amount: n, mode, note });
      setMsg({ title: "Thank-you to send", message: r.message, guard: r.guard });
      setAmount(""); setNote("");
      toast(`Recorded ${inr(n)} from ${r.balance.name}`);
      await load(); onChange();
    } catch (e) { toast((e as Error).message, "err"); }
  };

  const remind = async (id: string) => {
    try {
      const r = await api.reminder(id);
      setMsg({ title: "Payment reminder to send yourself (not sent by the agent)", message: r.message, guard: r.guard });
    } catch (e) { toast((e as Error).message, "err"); }
  };

  const reset = async () => {
    if (!confirm("Forget every invoice and payment recorded here? Starting balances stay.")) return;
    await api.resetLedger(); toast("Payments and invoices cleared"); await load();
  };

  return (
    <div className="split">
      <div className="col-left">
        <Card title="Record a payment" icon={<HandCoins size={18} />}>
          <p className="muted small">What a store paid you. This lowers their outstanding balance, and a payment that
            clears an old overdue balance lifts the credit hold on their next order.</p>
          <div className="form">
            <label>Store
              <select value={pick} onChange={(e) => setPick(e.target.value)}>
                {rows.map((r) => <option key={r.customer_id} value={r.customer_id}>{r.customer_id} · {r.name}</option>)}
              </select>
            </label>
            <label>Amount (₹)
              <input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="20000" />
            </label>
            <label>Paid by
              <select value={mode} onChange={(e) => setMode(e.target.value)}>{MODES.map((m) => <option key={m}>{m}</option>)}</select>
            </label>
            <label>Note (optional)
              <input value={note} onChange={(e) => setNote(e.target.value)} />
            </label>
            <button className="btn primary block" onClick={record}><Check size={16} /> Record payment</button>
          </div>
          <p className="muted small">You can also say it on the Add an order page → Say it: "Apna Chemist ne bees hazaar UPI se diye".</p>
        </Card>
        {msg && (
          <Card title={msg.title}>
            <div className="wa"><WhatsAppBubble text={msg.message} /></div>
            <p className="muted small">{msg.guard.passed ? "✅ guard passed" : "⛔ guard blocked this message"}
              {msg.guard.model_source ? ` · ${msg.guard.model_source}` : ""}</p>
          </Card>
        )}
        <button className="btn ghost sm" onClick={reset}><RotateCcw size={14} /> Reset demo payments and invoices</button>
      </div>

      <div className="col-right">
        <div className="toolbar"><strong>Who owes what</strong>
          <button className="btn ghost sm" onClick={load}><RefreshCw size={14} /> Refresh</button></div>
        <div className="stack">
          {rows.map((r) => (
            <div key={r.customer_id} className={`qcard tone-${r.tone}`} onClick={() => setPick(r.customer_id)}
              style={{ cursor: "pointer", outline: pick === r.customer_id ? "2px solid #4f6bed" : "none" }}>
              <div className="qcard-head">
                <div className="qcard-main">
                  <div className="qcard-cust">{r.name}</div>
                  <div className="muted small">{r.action}</div>
                </div>
                <div className="qcard-value">{inr(r.outstanding)}<div className="muted small">of {inr(r.credit_limit)} limit · {r.used_pct}%</div></div>
                <span className={`status status-${r.tone === "bad" ? "rejected" : r.tone === "warn" ? "pending" : "approved"}`}>
                  {r.overdue_days ? `${r.overdue_days} days overdue` : r.overdue_cleared ? "overdue cleared" : "on time"}
                </span>
                {r.outstanding > 0 && (
                  <button className="btn sm" onClick={(e) => { e.stopPropagation(); remind(r.customer_id); }}>
                    <BellRing size={14} /> Remind
                  </button>
                )}
              </div>
            </div>
          ))}
          {detail && (
            <Card title={`${detail.balance.name}: ledger`}>
              <p className="small">Started at {inr(detail.balance.starting)} · invoiced since {inr(detail.balance.invoiced)} ·
                paid since {inr(detail.balance.paid)} · <b>outstanding {inr(detail.balance.outstanding)}</b> ·
                room left {inr(detail.balance.headroom)}</p>
              {detail.invoices.length === 0 && detail.payments.length === 0 ? <p className="muted small">Nothing recorded yet.</p> : (
                <ul className="qlines">
                  {detail.invoices.map((i) => (
                    <li key={i.order_id}><span>Invoice {i.order_id} · delivery {i.delivery_on}</span>
                      <span className="muted">{inr(i.amount)} due {i.due_on}</span></li>
                  ))}
                  {detail.payments.map((p) => (
                    <li key={p.id}><span>Payment {p.paid_on} · {p.mode || "—"}</span><span className="muted">−{inr(p.amount)}</span></li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
