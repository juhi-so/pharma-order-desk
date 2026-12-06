import { useCallback, useEffect, useState } from "react";
import { Bot, ClipboardList, RefreshCw, Trash2 } from "lucide-react";
import { api, fmtDay, inr, type AutopilotSettings, type Digest, type OrderRow } from "../api";
import { Card, ChannelIcon, Empty, Segmented } from "../components";

type Filter = "check" | "confirmed" | "all" | "closed";
type Toast = (m: string, k?: "ok" | "err") => void;
const TONE: Record<string, string> = { needs_check: "orange", on_hold: "red", confirmed: "green", rejected: "gray", cancelled: "gray" };
const BY: Record<string, string> = { owner: "You", autopilot: "Autopilot" };

export default function Orders({ meta, refreshKey, onChange, toast, onOpen }: {
  meta: { customers: { customer_id: string; name: string }[] }; refreshKey: number; onChange: () => void; toast: Toast;
  onOpen: (orderId: string) => void;
}) {
  const [rows, setRows] = useState<OrderRow[]>([]);
  const [ap, setAp] = useState<AutopilotSettings | null>(null);
  const [dg, setDg] = useState<Digest | null>(null);
  const [filter, setFilter] = useState<Filter>("check");
  const [after, setAfter] = useState("5");
  const [cap, setCap] = useState("15000");

  const load = useCallback(async () => {
    try {
      const r = await api.orders();
      setRows(r.rows); setAp(r.autopilot);
      setAfter(String(r.autopilot.after)); setCap(String(r.autopilot.max_value));
      setDg(await api.digest());
    } catch (e) { toast((e as Error).message, "err"); }
  }, [toast]);
  useEffect(() => { load(); }, [load, refreshKey]);

  const count = (f: Filter) => rows.filter((r) => match(r, f)).length;
  const match = (r: OrderRow, f: Filter) =>
    f === "all" ? true : f === "check" ? r.status === "needs_check" || r.status === "on_hold"
      : f === "confirmed" ? r.status === "confirmed" : r.status === "rejected" || r.status === "cancelled";
  const shown = rows.filter((r) => match(r, filter));
  const waitingValue = rows.filter((r) => match(r, "check")).reduce((a, r) => a + r.value, 0);

  const save = async (body: Parameters<typeof api.setAutopilot>[0], msg?: string) => {
    try { setAp(await api.setAutopilot(body)); if (msg) toast(msg); } catch (e) { toast((e as Error).message, "err"); }
  };
  const clear = async () => {
    if (!confirm("Remove every order, invoice, payment and trust count shown here? (demo reset)")) return;
    await api.clearOrders(); toast("Order book cleared"); await load(); onChange();
  };
  const name = (id: string) => meta.customers.find((c) => c.customer_id === id)?.name ?? id;

  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><span>Waiting for your check</span><strong>{count("check")}</strong></div>
        <div className="stat"><span>Value waiting</span><strong>{inr(waitingValue)}</strong></div>
        <div className="stat"><span>Confirmed orders</span><strong>{count("confirmed")}</strong></div>
        <div className="stat"><span>Invoiced so far</span><strong>{inr(dg?.invoiced ?? 0)}</strong></div>
      </div>

      <Card title="Autopilot: let the agent confirm trusted orders for you" icon={<Bot size={18} />}
        actions={<label className="switch"><input type="checkbox" checked={!!ap?.autopilot} onChange={(e) => save({ on: e.target.checked }, e.target.checked ? "Autopilot is on" : "Autopilot is off")} /><span /> {ap?.autopilot ? "On" : "Off"}</label>}>
        <p className="muted small">
          Off by default. When on, an order from a store is confirmed without asking only if that store has had{" "}
          <b>{ap?.after ?? 5}</b> orders in a row confirmed with no change from you <i>and</i> this one is a clean, typed order under{" "}
          <b>{inr(ap?.max_value ?? 15000)}</b> with every medicine matched exactly, nothing on hold, no unusual quantity, no possible duplicate, and the store is not overdue.
          Voice notes and photos are always checked by you. Any edit, rejection or cancellation resets that store's count.
        </p>
        <div className="form row">
          <label>Clean confirmations in a row
            <input inputMode="numeric" value={after} onChange={(e) => setAfter(e.target.value)} onBlur={() => Number(after) > 0 && save({ after: Number(after) })} />
          </label>
          <label>Never auto-confirm above (₹)
            <input inputMode="numeric" value={cap} onChange={(e) => setCap(e.target.value)} onBlur={() => Number(cap) >= 0 && save({ max_value: Number(cap) })} />
          </label>
        </div>
        {ap && Object.keys(ap.streaks).length > 0 && (
          <div className="meta-row" style={{ marginTop: 10 }}>
            {Object.entries(ap.streaks).map(([id, n]) => (
              <span key={id} className="chip">{name(id)}: {Math.min(n, ap.after)} of {ap.after}{n >= ap.after ? " · trusted" : ""}</span>
            ))}
            <button className="btn ghost sm" onClick={() => save({ reset: true }, "Trust counts reset")}>Reset trust</button>
          </div>
        )}
      </Card>

      {dg && (dg.attention.length > 0 || dg.unclear_names.length > 0) && (
        <Card title="Needs your attention today">
          <ul className="reasons">
            {dg.attention.map((a) => (<li key={a.name}><b>{a.name}</b> owes {inr(a.outstanding)}{a.overdue_days ? `, ${a.overdue_days} days overdue` : ""}. {a.action}</li>))}
            {dg.unclear_names.map((u) => <li key={u.name}>The agent keeps being unsure about “{u.name}” ({u.times} times). Pick it once and it is remembered.</li>)}
          </ul>
        </Card>
      )}

      <div className="toolbar">
        <Segmented<Filter> value={filter} onChange={setFilter}
          options={([["check", "Waiting for your check"], ["confirmed", "Confirmed"], ["closed", "Rejected or cancelled"], ["all", "All"]] as [Filter, string][])
            .map(([f, l]) => ({ value: f, label: <>{l} <span className="count">{count(f)}</span></> }))} />
        <div className="actions">
          <button className="btn ghost sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
          <button className="btn ghost sm" onClick={clear}><Trash2 size={14} /> Clear all (demo reset)</button>
        </div>
      </div>

      {shown.length === 0 ? (
        <Card><Empty icon={<ClipboardList size={34} />} title={filter === "check" ? "Nothing is waiting for you" : "No orders here yet"}>
          Use <b>Add an order</b> to enter one. Confirmed orders show up here with their delivery day.
        </Empty></Card>
      ) : (
        <Card>
          <div className="table-wrap flush">
            <table className="ck orders-table">
              <thead><tr><th>Order</th><th>Store</th><th>Came as</th><th className="num">Value</th><th>Status</th><th>Delivery</th><th>Confirmed by</th><th /></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.order_id} className="clickable" onClick={() => onOpen(r.order_id)}>
                    <td className="mono"><b>{r.order_id}</b><div className="muted tiny">{r.created_at.replace("T", " ").slice(0, 16)}</div></td>
                    <td>{r.customer}</td>
                    <td><span className={`chan chan-${r.channel}`}><ChannelIcon channel={r.channel} size={12} />{r.channel}</span></td>
                    <td className="num">{inr(r.invoice_amount ?? r.value)}</td>
                    <td><span className={`pill tone-${TONE[r.status]}`}>{r.status_label}</span></td>
                    <td>{fmtDay(r.delivery_on)}</td>
                    <td>{r.confirmed_by ? BY[r.confirmed_by] ?? r.confirmed_by : "—"}{r.edits > 0 && <div className="muted tiny">{r.edits} edit{r.edits > 1 ? "s" : ""}</div>}</td>
                    <td className="num"><button className="btn sm" onClick={(e) => { e.stopPropagation(); onOpen(r.order_id); }}>{r.status === "needs_check" || r.status === "on_hold" ? "Check and confirm" : "Open"}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
