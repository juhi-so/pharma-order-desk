import { useEffect, useMemo, useState } from "react";
import { Download, Search } from "lucide-react";
import { api, fmtDay, inr, type ProductRow, type StoreRow } from "../api";
import { Card, Segmented } from "../components";

type View = "medicines" | "stores";

export default function Catalogue({ refreshKey, toast }: { refreshKey: number; toast: (m: string, k?: "ok" | "err") => void }) {
  const [view, setView] = useState<View>("medicines");
  const [q, setQ] = useState("");
  const [meds, setMeds] = useState<ProductRow[]>([]);
  const [stores, setStores] = useState<StoreRow[]>([]);
  useEffect(() => {
    Promise.all([api.products(), api.stores()]).then(([m, s]) => { setMeds(m); setStores(s); })
      .catch((e) => toast((e as Error).message, "err"));
  }, [refreshKey, toast]);
  const ql = q.trim().toLowerCase();
  const shownMeds = useMemo(() => meds.filter((m) => !ql || `${m.name} ${m.generic} ${m.sku} ${m.aliases.join(" ")}`.toLowerCase().includes(ql)), [meds, ql]);
  const shownStores = useMemo(() => stores.filter((s) => !ql || `${s.name} ${s.city} ${s.customer_id}`.toLowerCase().includes(ql)), [stores, ql]);
  const flagTone = (f: string) => (f === "OK" ? "green" : f === "Running low" ? "orange" : "red");

  return (
    <div className="stack">
      <div className="toolbar">
        <Segmented<View> value={view} onChange={setView}
          options={[{ value: "medicines", label: <>Medicines and stock <span className="count">{meds.length}</span></> },
                    { value: "stores", label: <>Stores (your customers) <span className="count">{stores.length}</span></> }]} />
        <div className="actions">
          <label className="search"><Search size={14} /><input placeholder={view === "medicines" ? "Search name, salt, ID or short name" : "Search store or city"} value={q} onChange={(e) => setQ(e.target.value)} /></label>
          <a className="btn ghost sm" href={`/api/export/${view === "medicines" ? "products" : "customers"}.csv`} download><Download size={14} /> Export CSV</a>
        </div>
      </div>

      {view === "medicines" ? (
        <Card><div className="table-wrap flush"><table className="ck">
          <thead><tr><th>ID</th><th>Medicine</th><th>Salt</th><th>Pack</th><th>Schedule</th><th className="num">Trade price</th><th className="num">In stock</th>
            <th>Batch · expiry</th><th className="num">Sold, 30 days</th><th>Status</th></tr></thead>
          <tbody>{shownMeds.map((m) => (
            <tr key={m.sku}>
              <td className="mono">{m.sku}</td>
              <td><b>{m.name}</b><div className="muted tiny">Also called: {m.aliases.slice(0, 4).join(", ")}</div></td>
              <td>{m.generic}</td><td>{m.pack}</td><td>{m.schedule}</td>
              <td className="num">{inr(m.price)}<div className="muted tiny">MRP {inr(m.mrp)}</div></td>
              <td className="num"><b>{m.stock}</b>{m.cover_days != null && <div className="muted tiny">lasts {m.cover_days} days</div>}</td>
              <td><span className="mono">{m.batch}</span><div className="muted tiny">{m.expiry}{m.expiry_days != null ? ` · ${m.expiry_days} days` : ""}</div></td>
              <td className="num">{m.sold_30}</td>
              <td><span className={`pill tone-${flagTone(m.flag)}`}>{m.flag}</span></td>
            </tr>))}</tbody></table></div></Card>
      ) : (
        <Card><div className="table-wrap flush"><table className="ck">
          <thead><tr><th>ID</th><th>Store</th><th>City</th><th>Language</th><th>Drug licence</th><th className="num">Credit limit</th><th className="num">Owes</th>
            <th>Standing</th><th>Last order</th><th className="num">Sales, 90 days</th></tr></thead>
          <tbody>{shownStores.map((s) => (
            <tr key={s.customer_id}>
              <td className="mono">{s.customer_id}</td><td><b>{s.name}</b></td><td>{s.city}</td><td>{s.language}</td>
              <td><span className="mono">{s.licence_no}</span><div className={`tiny ${s.licence_ok ? "muted" : "bad-text"}`}>{s.licence_ok ? `valid to ${s.licence_expiry}` : `expired ${s.licence_expiry}`}</div></td>
              <td className="num">{inr(s.credit_limit)}</td>
              <td className="num"><b>{inr(s.outstanding)}</b><div className="muted tiny">{s.used_pct}% of limit</div></td>
              <td><span className={`pill tone-${s.tone === "ok" ? "green" : s.tone === "warn" ? "orange" : "red"}`}>{s.overdue_days ? `${s.overdue_days} days overdue` : s.tone === "ok" ? "Good standing" : "Near limit"}</span></td>
              <td>{s.last_order ? fmtDay(s.last_order) : "—"}<div className="muted tiny">{s.orders_90} orders in 90 days</div></td>
              <td className="num">{inr(s.sales_90)}</td>
            </tr>))}</tbody></table></div></Card>
      )}
    </div>
  );
}
