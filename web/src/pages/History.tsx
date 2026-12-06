import { useCallback, useEffect, useState } from "react";
import { ChevronDown, History as HistoryIcon, RefreshCw, Trash2 } from "lucide-react";
import { api, inr, type Decision, type HistoryDetail, type HistoryList, type Profile } from "../api";
import { Card, ChannelIcon, DecisionPill, Empty, JsonBlock, LinesTable, Reasons, WhatsAppBubble } from "../components";

export default function History({ meta, toast, onChange }: {
  meta: { customers: { customer_id: string; name: string }[] };
  toast: (m: string, k?: "ok" | "err") => void; onChange: () => void;
}) {
  const [who, setWho] = useState("");
  const [list, setList] = useState<HistoryList | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [detail, setDetail] = useState<HistoryDetail | null>(null);

  const load = useCallback(async () => {
    try {
      setList(await api.history(who));
      setProfile(who ? await api.profile(who) : null);
    } catch (e) {
      toast((e as Error).message, "err");
    }
  }, [who, toast]);

  useEffect(() => { load(); }, [load]);

  const toggle = async (id: number) => {
    if (open === id) { setOpen(null); setDetail(null); return; }
    setOpen(id);
    setDetail(null);
    try { setDetail(await api.historyDetail(id)); } catch (e) { toast((e as Error).message, "err"); }
  };

  const clear = async () => {
    if (!confirm("Delete the logged orders and conversations? (Approvals are kept.)")) return;
    await api.clearHistory();
    toast("Order history cleared");
    setOpen(null); setDetail(null);
    load(); onChange();
  };

  const by = list?.by_decision ?? {};
  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><span>Orders handled</span><strong>{list?.total ?? 0}</strong></div>
        <div className="stat"><span>Waiting for your check</span><strong>{list?.pending ?? 0}</strong></div>
        <div className="stat"><span>Held by a rule</span><strong>{by.hold ?? 0}</strong></div>
        <div className="stat"><span>Had something unclear</span><strong>{by.ask ?? 0}</strong></div>
      </div>

      <div className="toolbar">
        <div className="hist-select">
          <label className="muted small">Show only this store</label>
          <select value={who} onChange={(e) => setWho(e.target.value)}>
            <option value="">All stores</option>
            {meta.customers.map((c) => <option key={c.customer_id} value={c.customer_id}>{c.customer_id} · {c.name}</option>)}
          </select>
        </div>
        <div className="actions">
          <button className="btn ghost sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
          <button className="btn ghost sm" onClick={clear}><Trash2 size={14} /> Clear history</button>
        </div>
      </div>

      {profile && (
        <Card title={`${profile.customer.name} · ${profile.customer.city}`} icon={<HistoryIcon size={18} />}>
          <div className="profile-grid">
            <div>
              <div className="muted small">Credit position</div>
              <div><strong>{inr(profile.customer.outstanding)}</strong> of {inr(profile.customer.credit_limit)} limit</div>
              <div className="muted small">Longest overdue: {profile.customer.max_days_overdue} days · Licence valid to {profile.customer.licence_expiry}</div>
            </div>
            <div>
              <div className="muted small">What they usually order</div>
              <ul className="qlines">
                {profile.usual.map((u) => (
                  <li key={u.sku}>{u.brand} <span className="muted small">· {u.times}× · usually {u.typical_qty}</span></li>
                ))}
              </ul>
            </div>
            <div>
              <div className="muted small">Short forms the agent remembers</div>
              {profile.learned.length === 0
                ? <div className="muted small">None yet.</div>
                : <ul className="qlines">{profile.learned.map((l, i) => <li key={i}><span className="mono">{l.short_form}</span> → {l.brand}</li>)}</ul>}
              {profile.last_order && <div className="muted small" style={{ marginTop: 8 }}>Last order: {profile.last_order.date}</div>}
            </div>
          </div>
        </Card>
      )}

      {!list || list.rows.length === 0 ? (
        <Card>
          <Empty icon={<HistoryIcon size={36} />} title="No orders logged yet">
            Add an order on the Add an order page. Every order the agent reads, with what it understood, is kept here.
          </Empty>
        </Card>
      ) : (
        list.rows.map((r) => (
          <div key={r.id} className="qcard">
            <div className="qcard-head" onClick={() => toggle(r.id)}>
              <div className="qcard-id">#{r.id}</div>
              <div className="qcard-main">
                <div className="qcard-cust">{r.customer}</div>
                <div className="muted small">
                  {r.order_id} · <ChannelIcon channel={r.channel} size={12} /> {r.channel} · {r.language} · {r.when.replace("T", " ")} · {r.messages} messages
                  {r.open ? " · waiting for an answer" : ""}
                </div>
              </div>
              <DecisionPill decision={r.decision as Decision} />
              {r.approval && <span className={`status ${r.approval}`}>{r.approval}</span>}
              <div className="qcard-value">{r.value > 0 ? inr(r.value) : "—"}</div>
              <ChevronDown className="chev" size={18} style={{ transform: open === r.id ? "rotate(180deg)" : undefined }} />
            </div>
            {open === r.id && (
              <div className="qcard-body">
                {!detail ? <p className="muted">Loading…</p> : (
                  <div className="stack">
                    <div className="wa">
                      {detail.turns.map((t, i) => (
                        <WhatsAppBubble key={i} side={t.who === "buyer" ? "in" : "out"} text={t.text}
                          meta={t.who === "agent" && t.guard_passed !== null
                            ? <span className="tiny">{t.guard_passed ? "guard passed" : "guard blocked"}</span>
                            : t.channel && t.channel !== "text" ? <span className="tiny">{t.channel} · {t.source}</span> : undefined} />
                      ))}
                    </div>
                    <LinesTable lines={detail.result.lines} />
                    <Reasons reasons={detail.result.reasons} />
                    <JsonBlock data={detail.json} />
                  </div>
                )}
              </div>
            )}
          </div>
        ))
      )}
    </div>
  );
}
