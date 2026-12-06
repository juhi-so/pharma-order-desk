import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Truck } from "lucide-react";
import { api, inr, type DeliveryDay } from "../api";
import { Card, Empty } from "../components";

export default function Deliveries({ refreshKey, toast, onOpen }: {
  refreshKey: number; toast: (m: string, k?: "ok" | "err") => void; onOpen: (orderId: string) => void;
}) {
  const [days, setDays] = useState<DeliveryDay[]>([]);
  const load = useCallback(async () => {
    try { setDays(await api.deliveries()); } catch (e) { toast((e as Error).message, "err"); }
  }, [toast]);
  useEffect(() => { load(); }, [load, refreshKey]);

  return (
    <div className="stack">
      <div className="toolbar">
        <p className="muted small" style={{ margin: 0 }}>The delivery day is picked when you confirm: the city's route day after the 2 pm cut-off, with a one-day lead.</p>
        <button className="btn ghost sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>
      {days.length === 0 ? (
        <Card><Empty icon={<Truck size={34} />} title="No deliveries scheduled">Confirm an order and its delivery day appears here.</Empty></Card>
      ) : days.map((d) => (
        <Card key={d.day} title={<>{d.label} <span className="count">{d.orders.length} order{d.orders.length > 1 ? "s" : ""}</span></>} icon={<Truck size={18} />}>
          <table className="ck orders-table">
            <thead><tr><th>Order</th><th>Store</th><th>City</th><th className="num">Invoice</th></tr></thead>
            <tbody>
              {d.orders.map((o) => (
                <tr key={o.order_id} className="clickable" onClick={() => onOpen(o.order_id)}>
                  <td className="mono"><b>{o.order_id}</b></td><td>{o.customer}</td><td>{o.city}</td><td className="num">{inr(o.invoice_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  );
}
