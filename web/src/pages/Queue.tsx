import { useCallback, useEffect, useState } from "react";
import { Check, ChevronDown, Inbox, RefreshCw, X } from "lucide-react";
import { api, inr, type Approval, type Digest } from "../api";
import { Card, ChannelIcon, DecisionPill, Empty, Segmented, WhatsAppBubble } from "../components";

type Filter = "pending" | "approved" | "rejected" | "all";

export default function Queue({ onChange, toast }: { onChange: () => void; toast: (m: string, k?: "ok" | "err") => void }) {
  const [rows, setRows] = useState<Approval[]>([]);
  const [filter, setFilter] = useState<Filter>("pending");
  const [open, setOpen] = useState<string | null>(null);
  const [dg, setDg] = useState<Digest | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api.approvals());
      setDg(await api.digest());
    } catch (e) {
      toast((e as Error).message, "err");
    }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const decide = async (id: string, status: "approved" | "rejected") => {
    try {
      const r = await api.decide(id, status);
      toast(status === "approved" ? `${id} approved. Delivery ${r.delivery_on ?? "scheduled"}` : `${id} rejected`);
      await load();
      onChange();
    } catch (e) {
      toast((e as Error).message, "err");
    }
  };

  const count = (s: Filter) => (s === "all" ? rows.length : rows.filter((r) => r.status === s).length);
  const shown = filter === "all" ? rows : rows.filter((r) => r.status === filter);
  const pendingValue = rows.filter((r) => r.status === "pending").reduce((a, r) => a + r.value, 0);

  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><span>Waiting</span><strong>{count("pending")}</strong></div>
        <div className="stat"><span>Value waiting</span><strong>{inr(pendingValue)}</strong></div>
        <div className="stat"><span>Approved</span><strong>{count("approved")}</strong></div>
        <div className="stat"><span>Rejected</span><strong>{count("rejected")}</strong></div>
      </div>

      {dg && (dg.attention.length > 0 || dg.deliveries.length > 0 || dg.unclear_names.length > 0) && (
        <Card title="Today at a glance">
          <div className="grid-2">
            <div>
              <h5>Needs your attention</h5>
              <ul className="reasons">
                {dg.attention.map((a) => (<li key={a.name}><b>{a.name}</b>: owes {inr(a.outstanding)}
                  {a.overdue_days ? `, ${a.overdue_days} days overdue` : ""}. {a.action}</li>))}
                {dg.attention.length === 0 && <li>Nobody is overdue or near their credit limit.</li>}
              </ul>
              {dg.unclear_names.length > 0 && (<>
                <h5>Names the agent keeps asking about</h5>
                <ul className="reasons">{dg.unclear_names.map((u) => <li key={u.name}>"{u.name}" ({u.times}×)</li>)}</ul></>)}
            </div>
            <div>
              <h5>Deliveries scheduled</h5>
              <ul className="reasons">
                {dg.deliveries.map((x) => (<li key={x.day}><b>{x.day}</b>: {x.orders.map((o) => o.customer).join(", ")}</li>))}
                {dg.deliveries.length === 0 && <li>None yet. Approve an order to schedule one.</li>}
              </ul>
              <p className="muted small">Invoiced {inr(dg.invoiced)} · payments recorded {inr(dg.received)}</p>
            </div>
          </div>
        </Card>
      )}

      <div className="toolbar">
        <Segmented<Filter> value={filter} onChange={setFilter}
          options={(["pending", "approved", "rejected", "all"] as Filter[]).map((f) => ({
            value: f, label: <>{f[0].toUpperCase() + f.slice(1)} <span className="count">{count(f)}</span></>,
          }))} />
        <button className="btn ghost sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>

      {shown.length === 0 ? (
        <Card>
          <Empty icon={<Inbox size={36} />} title={filter === "pending" ? "Nothing waiting" : "Nothing here"}>
            Process an order on the Order desk and send it for approval. Nothing is confirmed to the buyer until the owner approves.
          </Empty>
        </Card>
      ) : (
        shown.map((a) => (
          <div key={a.order_id} className={`qcard status-${a.status}`}>
            <div className="qcard-head" onClick={() => setOpen(open === a.order_id ? null : a.order_id)}>
              <div className="qcard-id">{a.order_id}</div>
              <div className="qcard-main">
                <div className="qcard-cust">{a.customer}</div>
                <div className="muted small">
                  <ChannelIcon channel={a.channel} size={12} /> {a.channel} · {a.language} · {a.lines.length} line{a.lines.length === 1 ? "" : "s"}
                </div>
              </div>
              <DecisionPill decision={a.decision} />
              <div className="qcard-value">{inr(a.value)}</div>
              <span className={`status status-${a.status}`}>{a.status}</span>
              <ChevronDown size={18} className={`chev ${open === a.order_id ? "up" : ""}`} />
            </div>
            {open === a.order_id && (
              <div className="qcard-body">
                <div className="grid-2">
                  <div>
                    <h5>Lines</h5>
                    <ul className="qlines">
                      {a.lines.map((l, i) => (
                        <li key={i}>
                          <span>{l.brand ?? l.query}</span>
                          <span className="muted">{l.filled ?? "—"} / {l.qty ?? "?"} strips</span>
                        </li>
                      ))}
                    </ul>
                    {a.reasons.length > 0 && (<><h5>Notes</h5><ul className="reasons">{a.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></>)}
                  </div>
                  <div>
                    <h5>Reply that will be sent</h5>
                    <div className="wa"><WhatsAppBubble text={a.reply} /></div>
                  </div>
                </div>
                {a.fulfilment && (
                  <div className="grid-2">
                    <div>
                      <h5>Delivery and invoice</h5>
                      <ul className="reasons">
                        <li>Delivery on <b>{a.fulfilment.delivery_on}</b>. {a.fulfilment.delivery_reason}</li>
                        <li>Invoice <b>{inr(a.fulfilment.invoice_amount)}</b> for what ships, due {a.fulfilment.due_on}.</li>
                      </ul>
                    </div>
                    <div>
                      <h5>Confirmation to the chemist</h5>
                      <div className="wa"><WhatsAppBubble text={a.fulfilment.message} /></div>
                      <p className="muted small">{a.fulfilment.guard.passed ? "✅ guard passed" : "⛔ guard blocked this message, do not send"}</p>
                    </div>
                  </div>
                )}
                {a.decided_at && <p className="muted small">Decided at {a.decided_at.replace("T", " ")}</p>}
              </div>
            )}
            {a.status === "pending" && (
              <div className="qcard-actions">
                <button className="btn danger-outline sm" onClick={() => decide(a.order_id, "rejected")}><X size={14} /> Reject</button>
                <button className="btn primary sm" onClick={() => decide(a.order_id, "approved")}><Check size={14} /> Approve</button>
              </div>
            )}
          </div>
        ))
      )}
    </div>
  );
}
