import { useEffect, useState } from "react";
import { Download, FileText } from "lucide-react";
import { api, fmtDay, inr, type InvoiceRow } from "../api";
import { Card, Empty } from "../components";

const TONE: Record<string, string> = { Paid: "green", "Part paid": "orange", Open: "blue", Overdue: "red" };

export default function Invoices({ refreshKey, toast }: { refreshKey: number; toast: (m: string, k?: "ok" | "err") => void }) {
  const [rows, setRows] = useState<InvoiceRow[]>([]);
  useEffect(() => { api.invoices().then(setRows).catch((e) => toast((e as Error).message, "err")); }, [refreshKey, toast]);
  const total = rows.reduce((a, r) => a + r.amount, 0);
  const open = rows.reduce((a, r) => a + r.balance, 0);
  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><span>Invoices raised</span><strong>{rows.length}</strong></div>
        <div className="stat"><span>Total invoiced</span><strong>{inr(total)}</strong></div>
        <div className="stat"><span>Still to collect on these</span><strong>{inr(open)}</strong></div>
        <div className="stat"><span>Overdue invoices</span><strong>{rows.filter((r) => r.status === "Overdue").length}</strong></div>
      </div>
      <div className="toolbar">
        <p className="muted small" style={{ margin: 0 }}>An invoice is raised the moment you confirm an order. Payments you record cover each store's old balance first, then its oldest invoice.</p>
        <div className="actions"><a className="btn ghost sm" href="/api/export/invoices.csv" download><Download size={14} /> Export CSV</a></div>
      </div>
      {rows.length === 0 ? (
        <Card><Empty icon={<FileText size={34} />} title="No invoices yet">Confirm an order and its invoice appears here, ready to print.</Empty></Card>
      ) : (
        <Card><div className="table-wrap flush"><table className="ck">
          <thead><tr><th>Invoice</th><th>Store</th><th>Issued</th><th>Due</th><th>Delivery</th><th className="num">Amount</th><th className="num">Paid</th><th>Status</th><th /></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.invoice_no}>
              <td className="mono"><b>{r.invoice_no}</b></td><td>{r.customer}</td><td>{fmtDay(r.issued_on)}</td><td>{fmtDay(r.due_on)}</td><td>{fmtDay(r.delivery_on)}</td>
              <td className="num">{inr(r.amount)}</td><td className="num">{inr(r.paid)}</td>
              <td><span className={`pill tone-${TONE[r.status]}`}>{r.status}</span></td>
              <td className="num"><a className="btn sm" href={`/api/invoices/${r.order_id}/print`} target="_blank" rel="noreferrer">Open and print</a></td>
            </tr>))}</tbody></table></div></Card>
      )}
    </div>
  );
}
