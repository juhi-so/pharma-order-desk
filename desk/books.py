"""The distributor's books: products and stock, stores, invoices (with printable copy) and CSV exports."""
import csv
import html
import io
import json
from datetime import date

from . import data as D
from . import ledger
from . import overview as V


def products(today=None):
    today = today or date.today()
    d = D.load()
    sold = V.units_last_30(today)
    out = []
    for sku, m in d["catalogue"].items():
        s = d["stock"].get(sku, {})
        qty = s.get("qty", 0)
        per_day = sold.get(sku, 0) / 30
        cover = round(qty / per_day) if per_day else None
        exp = (s["expiry"] - today).days if s.get("expiry") else None
        flag = ("Expires soon" if exp is not None and exp < 90 else "Running low" if cover is not None and cover < 14 else "OK")
        out.append(dict(sku=sku, name=m["brand"], generic=m["generic"], strength=m["strength"], pack=m["pack"],
                        schedule=m["schedule"], mrp=m["mrp"], price=m["ptr"], stock=qty, batch=s.get("batch", ""),
                        expiry=str(s.get("expiry", "")), expiry_days=exp, cover_days=cover, sold_30=round(sold.get(sku, 0)),
                        flag=flag, aliases=m["alias_list"] if "alias_list" in m else []))
    return out


def customers(today=None):
    today = today or date.today()
    d = D.load()
    con = D._db()
    V._ensure(con)
    last = dict(con.execute("SELECT customer_id, MAX(order_date) FROM sales_history GROUP BY customer_id").fetchall())
    s90 = dict(con.execute("SELECT customer_id, SUM(amount) FROM sales_history WHERE order_date>=date(?, '-90 day') "
                           "GROUP BY customer_id", (str(today),)).fetchall())
    n90 = dict(con.execute("SELECT customer_id, COUNT(DISTINCT order_no) FROM sales_history WHERE order_date>=date(?, '-90 day') "
                           "GROUP BY customer_id", (str(today),)).fetchall())
    con.close()
    out = []
    for r in ledger.dues(d["customers"]):
        c = d["customers"][r["customer_id"]]
        days = (c["licence_expiry"] - today).days
        out.append(dict(customer_id=r["customer_id"], name=c["name"], city=c["city"], language=c["language"],
                        licence_no=c["licence_no"], licence_expiry=str(c["licence_expiry"]), licence_days=days,
                        licence_ok=days >= 0, credit_limit=c["credit_limit"], outstanding=r["outstanding"],
                        used_pct=r["used_pct"], overdue_days=r["overdue_days"], standing=r["action"], tone=r["tone"],
                        last_order=last.get(r["customer_id"]), orders_90=n90.get(r["customer_id"], 0),
                        sales_90=round(s90.get(r["customer_id"], 0))))
    return out


def invoices(today=None):
    """One row per invoice. Payments cover the starting balance first, then the oldest invoice, as the ledger does."""
    today = today or date.today()
    d = D.load()
    con = D._db()
    rows = con.execute("SELECT i.order_id, i.customer_id, i.amount, i.issued_on, i.due_on, i.delivery_on FROM invoices i "
                       "ORDER BY i.issued_on, i.order_id").fetchall()
    con.close()
    out = []
    for cid in d["customers"]:
        mine = [r for r in rows if r[1] == cid]
        if not mine:
            continue
        b = ledger.balance(cid, d["customers"])
        spare = max(0.0, b["paid"] - b["starting"])
        for oid, _, amt, issued, due, deliv in mine:
            paid = min(spare, amt)
            spare -= paid
            status = "Paid" if paid >= amt - 0.005 else ("Part paid" if paid > 0 else ("Overdue" if due < str(today) else "Open"))
            out.append(dict(invoice_no=f"INV-{oid}", order_id=oid, customer_id=cid, customer=d["customers"][cid]["name"],
                            issued_on=issued, due_on=due, delivery_on=deliv, amount=round(amt, 2), paid=round(paid, 2),
                            balance=round(amt - paid, 2), status=status))
    out.sort(key=lambda r: (r["issued_on"], r["invoice_no"]), reverse=True)
    return out


def invoice_html(order_id):
    """A printable invoice page. Prices are trade prices; no tax is added because none is configured."""
    d = D.load()
    con = D._db()
    inv = con.execute("SELECT customer_id, amount, issued_on, due_on, delivery_on FROM invoices WHERE order_id=?", (order_id,)).fetchone()
    row = con.execute("SELECT result_json FROM orders WHERE order_id=?", (order_id,)).fetchone()
    con.close()
    if not inv or not row:
        raise KeyError(f"No invoice for {order_id}")
    cid, amount, issued, due, deliv = inv
    c = d["customers"][cid]
    res = json.loads(row[0])
    lines = []
    for ln in res["lines"]:
        a, sb = ln.get("allocation") or {}, ln.get("substitute")
        if sb and sb.get("answer") == "yes":
            sku, qty = sb["sku"], sb["allocation"]["filled"]
        else:
            sku, qty = ln["match"].get("sku"), a.get("filled", 0)
        if sku and qty:
            m = d["catalogue"][sku]
            lines.append((m["brand"], sku, d["stock"].get(sku, {}).get("batch", ""), qty, m["ptr"], round(qty * m["ptr"], 2)))
    e = html.escape
    body = "".join(f"<tr><td>{i}</td><td>{e(n)}</td><td>{sku}</td><td>{e(b)}</td><td class=r>{q}</td><td class=r>{p:,.2f}</td>"
                   f"<td class=r>{t:,.2f}</td></tr>" for i, (n, sku, b, q, p, t) in enumerate(lines, 1))
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>INV-{e(order_id)}</title><style>
body{{font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:#111;max-width:820px;margin:28px auto;padding:0 18px}}
h1{{margin:0 0 4px;font-size:22px}} .m{{color:#555}} table{{width:100%;border-collapse:collapse;margin-top:18px}}
th,td{{border-bottom:1px solid #ddd;padding:8px 6px;text-align:left}} th{{font-size:12px;text-transform:uppercase;color:#555}}
.r{{text-align:right}} .tot td{{font-weight:700;border-top:2px solid #111;border-bottom:0}} .box{{display:flex;gap:40px;margin-top:14px}}
button{{margin-top:18px;padding:8px 14px}} @media print{{button{{display:none}}}}</style></head><body>
<h1>Invoice INV-{e(order_id)}</h1><div class="m">Order {e(order_id)} · Issued {issued} · Due {due} · Delivery {deliv}</div>
<div class="box"><div><b>Bill to</b><br>{e(c['name'])}<br>{e(c['city'])}<br>Drug licence {e(c['licence_no'])}</div></div>
<table><thead><tr><th>#</th><th>Medicine</th><th>ID</th><th>Batch</th><th class=r>Units</th><th class=r>Rate (Rs)</th><th class=r>Amount (Rs)</th></tr></thead>
<tbody>{body}<tr class="tot"><td colspan=6 class=r>Total at trade price</td><td class=r>{amount:,.2f}</td></tr></tbody></table>
<p class="m">Trade prices. No tax is added in this demo. Created by the order desk and confirmed by the owner.</p>
<button onclick="window.print()">Print or save as PDF</button></body></html>"""


EXPORTS = dict(products=products, customers=customers, invoices=invoices)


def export_csv(kind):
    if kind == "orders":
        from . import orders as O
        rows = O.list_orders()
    elif kind in EXPORTS:
        rows = EXPORTS[kind]()
    else:
        raise KeyError(kind)
    buf = io.StringIO()
    if rows:
        cols = [k for k in rows[0] if not isinstance(rows[0][k], (list, dict))]
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return buf.getvalue()
