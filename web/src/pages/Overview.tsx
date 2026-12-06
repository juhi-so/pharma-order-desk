import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Info, PackageSearch } from "lucide-react";
import { api, inr, type Overview as OV } from "../api";
import { Card } from "../components";

function Bars({ rows, fmt = inr }: { rows: { label: string; value: number; note?: string }[]; fmt?: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <div className="bars">
      {rows.map((r) => (
        <div className="bar-row" key={r.label}>
          <span className="bar-label" title={r.label}>{r.label}{r.note ? <small> {r.note}</small> : null}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${Math.max(2, (r.value / max) * 100)}%` }} /></span>
          <span className="bar-val">{fmt(r.value)}</span>
        </div>
      ))}
    </div>
  );
}

export default function Overview({ refreshKey, toast }: { refreshKey: number; toast: (m: string, k?: "ok" | "err") => void }) {
  const [o, setO] = useState<OV | null>(null);
  const load = useCallback(async () => {
    try { setO(await api.overview()); } catch (e) { toast((e as Error).message, "err"); }
  }, [toast]);
  useEffect(() => { load(); }, [load, refreshKey]);
  if (!o) return <p className="muted">Loading…</p>;
  const k = o.kpis;
  return (
    <div className="stack">
      <div className="alert info"><Info size={18} /><div>{o.sample_note} ({o.history_rows.toLocaleString("en-IN")} order lines in the last six months.)</div></div>

      <div className="stats">
        <div className="stat"><span>Sales, last 30 days</span><strong>{inr(k.sales_30)}</strong>
          {k.change_pct != null && <small className={k.change_pct >= 0 ? "ok-text" : "bad-text"}>{k.change_pct >= 0 ? "▲" : "▼"} {Math.abs(k.change_pct)}% vs the 30 days before</small>}</div>
        <div className="stat"><span>Orders, last 30 days</span><strong>{k.orders_30}</strong><small>from {k.stores_30} stores</small></div>
        <div className="stat"><span>Owed to you now</span><strong>{inr(k.owed)}</strong><small className="bad-text">{inr(k.overdue)} of it is overdue</small></div>
        <div className="stat"><span>Confirmed in this app</span><strong>{k.confirmed_here}</strong><small>{inr(k.confirmed_here_value)} · {k.waiting} waiting for your check</small></div>
      </div>

      <div className="grid-2">
        <Card title="Sales by month">
          <Bars rows={o.monthly.map((m) => ({ label: m.month, value: m.sales }))} />
        </Card>
        <Card title="Who owes you, by how late">
          <Bars rows={o.ageing.map((a) => ({ label: a.label, value: a.amount }))} />
        </Card>
        <Card title="Best-selling medicines, last 30 days">
          <Bars rows={o.top_medicines.map((m) => ({ label: m.name, value: m.sales, note: `${m.units} strips` }))} />
        </Card>
        <Card title="Biggest stores, last 30 days">
          <Bars rows={o.top_stores.map((s) => ({ label: s.name, value: s.sales, note: s.city }))} />
        </Card>
        <Card title="Sales by city, last 30 days">
          <Bars rows={o.cities.map((c) => ({ label: c.city, value: c.sales }))} />
        </Card>
        <Card title="Running low: buy more soon" icon={<PackageSearch size={18} />}>
          {o.low_stock.length === 0 ? <p className="muted small">Nothing is running low.</p> : (
            <table className="ck"><thead><tr><th>Medicine</th><th className="num">In stock</th><th className="num">Lasts</th><th className="num">Suggested buy</th></tr></thead>
              <tbody>{o.low_stock.map((x) => (
                <tr key={x.sku}><td>{x.name}</td><td className="num">{x.qty}</td><td className="num">{x.cover_days} days</td><td className="num"><b>{x.suggested_reorder}</b></td></tr>))}</tbody></table>
          )}
          <p className="muted tiny">Lasts = stock divided by how fast it sold over the last 30 days. Suggested buy brings it to 30 days.</p>
        </Card>
      </div>

      <Card title="Close to expiry: sell first or return" icon={<AlertTriangle size={18} />}>
        {o.expiring.length === 0 ? <p className="muted small">Nothing expires in the next 6 months.</p> : (
          <table className="ck"><thead><tr><th>Medicine</th><th>Batch</th><th className="num">Strips</th><th>Expires</th><th className="num">Days left</th></tr></thead>
            <tbody>{o.expiring.map((x) => (
              <tr key={x.sku}><td>{x.name}</td><td className="mono">{x.batch}</td><td className="num">{x.qty}</td><td>{x.expiry}</td>
                <td className={`num ${x.expiry_days < 90 ? "bad-text" : ""}`}>{x.expiry_days}</td></tr>))}</tbody></table>
        )}
      </Card>
    </div>
  );
}
