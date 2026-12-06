import { useCallback, useEffect, useState } from "react";
import { AlertOctagon, Check, CheckCircle2, ChevronDown, Copy, Loader2, Plus, ShieldCheck, Trash2, Truck, X } from "lucide-react";
import { api, fmtDay, inr, type CatalogueItem, type OrderLine, type OrderView } from "../api";
import { ChannelIcon } from "../components";

const CHANNEL: Record<string, string> = {
  text: "Typed or pasted message", voice: "Voice (note or spoken command)", photo: "Photo of a chit",
};

type Toast = (m: string, k?: "ok" | "err") => void;

// "Dolo 650" + "650mg" would read "Dolo 650 650mg": show the strength only when the name does not already carry it.
const strengthOf = (name: string | null, strength: string) => {
  const num = strength.match(/[\d.]+/)?.[0];
  return !name || !strength || (num && name.includes(num)) ? "" : strength;
};

function LineRow({ l, busy, catalogue, onEdit }: {
  l: OrderLine; busy: boolean; catalogue: CatalogueItem[];
  onEdit: (body: { action: string; key?: string; sku?: string; qty?: number }) => void;
}) {
  const [qty, setQty] = useState(String(l.qty || ""));
  const [pick, setPick] = useState("");
  useEffect(() => setQty(String(l.qty || "")), [l.qty]);
  const tone = l.status === "ok" ? "ok" : l.status === "short" ? "warn" : "bad";
  const saveQty = () => {
    const n = Number(qty);
    if (n > 0 && n !== l.qty) onEdit({ action: "qty", key: l.key, qty: n });
  };
  return (
    <tr className={`ck-row ck-${tone}`}>
      <td className="num">{l.n}</td>
      <td>
        {l.name ? (
          <>
            <div className="ck-name">{l.name} <span className="muted small">{strengthOf(l.name, l.strength)}</span></div>
            <div className="muted tiny">{l.pack} · written as “{l.written}”{l.confidence != null && l.how ? ` · match ${Math.round(l.confidence * 100)}% (${l.how})` : ""}</div>
          </>
        ) : (
          <div className="ck-name bad-text">Medicine not chosen <span className="muted small">heard or written as “{l.written}”</span></div>
        )}
        {l.note && <div className={`ck-note ${tone}`}>{l.note}</div>}
        {(l.status === "check" || l.status === "not_found") && (
          <div className="ck-pick">
            {l.options.slice(0, 2).map((o) => (
              <button key={o.sku} className="btn sm primary" disabled={busy} onClick={() => onEdit({ action: "choose", key: l.key, sku: o.sku })}>
                Yes, it is {o.name} [{o.sku}]
              </button>
            ))}
            <select value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">{l.options.length ? "…or choose another medicine" : "Choose the medicine…"}</option>
              {l.options.length > 0 && <optgroup label="Closest matches">
                {l.options.map((o) => <option key={o.sku} value={o.sku}>{o.name} [{o.sku}]</option>)}
              </optgroup>}
              <optgroup label="Whole catalogue">
                {catalogue.map((c) => <option key={c.sku} value={c.sku}>{c.name} {c.strength} [{c.sku}]</option>)}
              </optgroup>
            </select>
            <button className="btn sm" disabled={busy || !pick} onClick={() => onEdit({ action: "choose", key: l.key, sku: pick })}>Use this</button>
          </div>
        )}
        {l.status === "replace_offer" && l.replacement && (
          <div className="ck-pick">
            <span className="small">Same salt available: <b>{l.replacement.name}</b> [{l.replacement.sku}] ({l.replacement.salt}){l.replacement.pack_differs ? ", pack size differs" : ""}.</span>
            <button className="btn sm" disabled={busy} onClick={() => onEdit({ action: "replace", key: l.key })}>Use replacement</button>
            <button className="btn ghost sm" disabled={busy} onClick={() => onEdit({ action: "no_replace", key: l.key })}>Leave it out</button>
          </div>
        )}
      </td>
      <td className="mono">{l.sku ?? "—"}</td>
      <td className="num">
        <input className="qty" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value)}
          onBlur={saveQty} onKeyDown={(e) => e.key === "Enter" && saveQty()} aria-label={`Units for line ${l.n}`} />
        {l.ships > 0 && l.ships !== l.qty && <div className="muted tiny">ships {l.ships}</div>}
      </td>
      <td className="num">{l.unit_price ? inr(l.unit_price) : "—"}</td>
      <td className="num">{l.value ? inr(l.value) : "—"}</td>
      <td className="num">
        <button className="icon-btn" title="Remove this line" disabled={busy} onClick={() => onEdit({ action: "remove", key: l.key })}><Trash2 size={15} /></button>
      </td>
    </tr>
  );
}

export default function OrderReview({ orderId, initial, onClose, onChanged, toast }: {
  orderId: string; initial?: OrderView; onClose: () => void; onChanged: () => void; toast: Toast;
}) {
  const [v, setV] = useState<OrderView | null>(initial ?? null);
  const [catalogue, setCatalogue] = useState<CatalogueItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [addSku, setAddSku] = useState("");
  const [addQty, setAddQty] = useState("");
  const [showSrc, setShowSrc] = useState(false);
  const [showMsg, setShowMsg] = useState(false);

  const load = useCallback(async () => {
    try { setV(await api.order(orderId)); } catch (e) { toast((e as Error).message, "err"); }
  }, [orderId, toast]);

  useEffect(() => { if (!initial) load(); api.catalogue().then(setCatalogue).catch(() => undefined); }, [initial, load]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);

  const run = async (fn: () => Promise<OrderView>, okMsg?: string) => {
    setBusy(true);
    try {
      setV(await fn());
      if (okMsg) toast(okMsg);
      onChanged();
    } catch (e) { toast((e as Error).message, "err"); } finally { setBusy(false); }
  };

  if (!v) return <div className="modal-back"><div className="modal"><div className="boot"><Loader2 className="spin" size={26} /></div></div></div>;

  const open = v.status === "needs_check" || v.status === "on_hold";
  const confirmed = v.status === "confirmed";
  const edit = (body: { action: string; key?: string; sku?: string; qty?: number }) => run(() => api.editOrder(v.order_id, body));
  const confirm = (override = false) => run(() => api.confirmOrder(v.order_id, override), `${v.order_id} confirmed`);
  const copy = () => navigator.clipboard?.writeText(v.confirmation_text).then(() => toast("Copied"));

  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={`Order ${v.order_id}`}>
        <header className="modal-head">
          <div>
            <h2>{confirmed ? "Order confirmed" : open ? "Check this order, then confirm" : `Order ${v.status_label.toLowerCase()}`}</h2>
            <div className="muted small">
              <b>{v.order_id}</b> · {v.customer}, {v.city} · <span className="inline-ic"><ChannelIcon channel={v.channel} size={12} /> {CHANNEL[v.channel]}</span>
              {v.source_label ? ` · ${v.source_label}` : ""}
            </div>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </header>

        <div className="modal-body">
          {open && v.hold.active && (
            <div className="alert bad">
              <AlertOctagon size={18} />
              <div>
                <b>A rule has put this order on hold.</b>
                <ul>{v.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
                {!v.hold.can_override && <div>The drug licence has expired, so this cannot be confirmed from here.</div>}
              </div>
            </div>
          )}
          {open && !v.hold.active && v.decision === "needs_approval" && (
            <div className="alert warn"><AlertOctagon size={18} /><div><b>Look closely before confirming.</b>
              <ul>{v.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></div></div>
          )}
          {open && v.reorder && v.reorder.answer === null && (
            <div className="alert info">
              <div>
                <b>“Same as last time” was written.</b> Last order ({v.reorder.date}):{" "}
                {v.reorder.items.map((i) => `${i.brand} × ${i.qty}`).join(", ")}.
                <div className="actions">
                  <button className="btn sm primary" disabled={busy} onClick={() => edit({ action: "repeat_yes" })}>Repeat that order</button>
                  <button className="btn sm" disabled={busy} onClick={() => edit({ action: "repeat_no" })}>No, do not repeat</button>
                </div>
              </div>
            </div>
          )}

          <div className="ck-store">
            <div><span>Store</span><strong>{v.customer}</strong><small>{v.city} · {v.customer_id}</small></div>
            <div><span>Owes you now</span><strong>{inr(v.balance.outstanding)}</strong>
              <small>of {inr(v.balance.credit_limit)} limit{v.balance.overdue_days ? ` · ${v.balance.overdue_days} days overdue` : ""}</small></div>
            <div><span>{confirmed ? "Delivery day" : "Delivery if confirmed now"}</span>
              <strong>{confirmed && v.fulfilment ? fmtDay(v.fulfilment.delivery_on) : v.delivery_if_confirmed?.day ?? "—"}</strong>
              <small>{confirmed && v.fulfilment ? `Invoice due ${fmtDay(v.fulfilment.due_on)}` : "Chosen by the city's route days"}</small></div>
          </div>

          <div className="table-wrap flush">
            <table className="ck">
              <thead>
                <tr><th>#</th><th>Medicine (exact name)</th><th>ID</th><th className="num">Units (strips)</th><th className="num">Rate</th><th className="num">Amount</th><th /></tr>
              </thead>
              <tbody>
                {v.lines.map((l) => (
                  confirmed || !open
                    ? (
                      <tr key={l.key} className="ck-row ck-ok">
                        <td className="num">{l.n}</td>
                        <td><div className="ck-name">{l.name ?? "—"} <span className="muted small">{strengthOf(l.name, l.strength)}</span></div>{l.note && <div className="ck-note ok">{l.note}</div>}</td>
                        <td className="mono">{l.sku ?? "—"}</td>
                        <td className="num"><b>{l.ships}</b></td>
                        <td className="num">{l.unit_price ? inr(l.unit_price) : "—"}</td>
                        <td className="num">{l.value ? inr(l.value) : "—"}</td><td />
                      </tr>
                    )
                    : <LineRow key={l.key + l.sku} l={l} busy={busy} catalogue={catalogue} onEdit={edit} />
                ))}
                {v.lines.length === 0 && <tr><td colSpan={7} className="muted center-pad">No medicine found in this order.</td></tr>}
              </tbody>
              <tfoot><tr><td colSpan={5} className="num">Order total at trade price</td><td className="num"><b>{inr(v.total)}</b></td><td /></tr></tfoot>
            </table>
          </div>

          {open && (
            <div className="ck-add">
              <span className="small muted">Missing a medicine?</span>
              <select value={addSku} onChange={(e) => setAddSku(e.target.value)}>
                <option value="">Add a medicine…</option>
                {catalogue.map((c) => <option key={c.sku} value={c.sku}>{c.name} {c.strength} [{c.sku}]</option>)}
              </select>
              <input className="qty" inputMode="numeric" placeholder="Units" value={addQty} onChange={(e) => setAddQty(e.target.value)} />
              <button className="btn sm" disabled={busy || !addSku || !(Number(addQty) > 0)}
                onClick={async () => { await edit({ action: "add", sku: addSku, qty: Number(addQty) }); setAddSku(""); setAddQty(""); }}>
                <Plus size={14} /> Add
              </button>
            </div>
          )}

          {confirmed && (
            <div className="alert ok">
              <CheckCircle2 size={18} />
              <div style={{ flex: 1 }}>
                <b>Confirmed{v.confirmed_by === "autopilot" ? " by autopilot" : ""}.</b> The invoice is raised and the delivery is scheduled.
                {v.fulfilment && <div className="small"><Truck size={13} style={{ verticalAlign: "-2px" }} /> {v.fulfilment.delivery_reason}</div>}
                <pre className="confirm-text">{v.confirmation_text}</pre>
                <button className="btn sm" onClick={copy}><Copy size={13} /> Copy confirmation</button>
              </div>
            </div>
          )}

          <button className="collapse-head plain" onClick={() => setShowSrc(!showSrc)}>
            <ChevronDown size={14} style={{ transform: showSrc ? "none" : "rotate(-90deg)" }} /> What the agent read from the order
          </button>
          {showSrc && (
            <div className="src-box">
              <div className="muted small">{v.input_source}</div>
              <pre>{v.input_text || "(nothing)"}</pre>
            </div>
          )}

          <button className="collapse-head plain" onClick={() => setShowMsg(!showMsg)}>
            <ChevronDown size={14} style={{ transform: showMsg ? "none" : "rotate(-90deg)" }} /> Optional: message to send the store afterwards
          </button>
          {showMsg && (
            <div className="src-box">
              <div className="muted small">
                Written in the store's language ({v.chemist_message.language}). Not sent for you. Safety check{" "}
                {v.chemist_message.guard_passed ? <><ShieldCheck size={12} style={{ verticalAlign: "-2px" }} /> passed</> : "failed"}.
              </div>
              <pre>{confirmed && v.fulfilment ? v.fulfilment.message : v.chemist_message.text}</pre>
            </div>
          )}
        </div>

        <footer className="modal-foot">
          {open ? (
            <>
              <div className="foot-note">
                {v.open_count > 0
                  ? <span className="bad-text">{v.open_count} item{v.open_count > 1 ? "s" : ""} to sort out before you can confirm.</span>
                  : <span className="ok-text"><Check size={14} style={{ verticalAlign: "-2px" }} /> Every line has an exact medicine, ID and units.</span>}
                {v.trust.after > 0 && <div className="muted tiny">Trust for {v.customer}: {v.trust.streak} of {v.trust.after} clean confirmations in a row.</div>}
              </div>
              <button className="btn ghost" disabled={busy} onClick={() => run(() => api.rejectOrder(v.order_id), `${v.order_id} rejected`).then(onClose)}>Reject order</button>
              {v.hold.active && v.hold.can_override ? (
                <button className="btn danger" disabled={busy || v.open_count > 0 || !v.lines.length}
                  onClick={() => window.confirm("A rule put this order on hold. Confirm it anyway?") && confirm(true)}>
                  Confirm anyway (override the hold)
                </button>
              ) : (
                <button className="btn primary" disabled={busy || v.open_count > 0 || v.hold.active || !v.lines.length} onClick={() => confirm(false)}>
                  {busy ? <Loader2 className="spin" size={16} /> : <Check size={16} />} Confirm order
                </button>
              )}
            </>
          ) : confirmed ? (
            <>
              <div className="foot-note muted small">Confirmed {v.confirmed_at?.replace("T", " ")} by {v.confirmed_by}</div>
              <button className="btn ghost" disabled={busy}
                onClick={() => window.confirm("Cancel this order? The invoice is removed and the balance goes back.") &&
                  run(() => api.cancelOrder(v.order_id), `${v.order_id} cancelled`)}>Cancel this order</button>
              <button className="btn primary" onClick={onClose}>Done</button>
            </>
          ) : <button className="btn primary" onClick={onClose}>Close</button>}
        </footer>
      </div>
    </div>
  );
}
