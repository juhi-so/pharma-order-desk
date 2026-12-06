"""Money in and out for each chemist: invoices (when the owner approves an order) and payments received.

The synthetic customers.csv gives each chemist a starting balance. The live balance is

    starting outstanding + invoices raised here - payments recorded here

The credit rules (limit, overdue) read the live balance, so a payment that clears an old balance lifts a hold
and an approved order uses up headroom. Nothing here moves real money: it records what the owner confirms.
"""
from datetime import date, datetime

from . import data as D


def _sum(con, table, customer_id):
    return con.execute(f"SELECT COALESCE(SUM(amount),0) FROM {table} WHERE customer_id=?", (customer_id,)).fetchone()[0]


def balance(customer_id, customers=None):
    c = (customers or D.load()["customers"])[customer_id]
    con = D._db()
    invoiced, paid = _sum(con, "invoices", customer_id), _sum(con, "payments", customer_id)
    con.close()
    base = c["outstanding"]
    outstanding = round(base + invoiced - paid, 2)
    overdue = 0 if paid >= base else c["max_days_overdue"]
    return dict(customer_id=customer_id, name=c["name"], credit_limit=c["credit_limit"], starting=base,
                invoiced=round(invoiced, 2), paid=round(paid, 2), outstanding=outstanding,
                headroom=round(c["credit_limit"] - outstanding, 2), overdue_days=overdue,
                overdue_cleared=bool(c["max_days_overdue"] and overdue == 0))


def live_customer(c):
    """The customer as the credit rules should see them: starting balance plus what happened since."""
    b = balance(c["customer_id"], {c["customer_id"]: c})
    out = dict(c)
    out["outstanding"] = b["outstanding"]
    out["max_days_overdue"] = b["overdue_days"]
    return out


def record_payment(customer_id, amount, mode="", ref="", note="", paid_on=None, by="owner"):
    amount = float(amount)
    if amount <= 0:
        raise ValueError("The amount must be more than zero.")
    if customer_id not in D.load()["customers"]:
        raise ValueError("Unknown chemist.")
    con = D._db()
    cur = con.execute(
        "INSERT INTO payments (customer_id, amount, mode, ref, note, paid_on, recorded_at, recorded_by) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (customer_id, amount, mode, ref, note, paid_on or str(date.today()), D._now(), by))
    con.commit()
    pid = cur.lastrowid
    con.close()
    return dict(payment_id=pid, **balance(customer_id))


def add_invoice(order_id, customer_id, amount, issued_on, delivery_on, due_on):
    con = D._db()
    con.execute("INSERT OR REPLACE INTO invoices VALUES (?,?,?,?,?,?)",
                (order_id, customer_id, round(float(amount), 2), str(issued_on), str(due_on), str(delivery_on)))
    con.commit()
    con.close()


def payments(customer_id):
    con = D._db()
    rows = con.execute("SELECT id, amount, mode, ref, note, paid_on, recorded_by FROM payments "
                       "WHERE customer_id=? ORDER BY id DESC", (customer_id,)).fetchall()
    con.close()
    return [dict(id=r[0], amount=r[1], mode=r[2], ref=r[3], note=r[4], paid_on=r[5], by=r[6]) for r in rows]


def invoices(customer_id):
    con = D._db()
    rows = con.execute("SELECT order_id, amount, issued_on, due_on, delivery_on FROM invoices "
                       "WHERE customer_id=? ORDER BY issued_on DESC, order_id", (customer_id,)).fetchall()
    con.close()
    return [dict(order_id=r[0], amount=r[1], issued_on=r[2], due_on=r[3], delivery_on=r[4]) for r in rows]


def dues(customers=None):
    """One row per chemist, most urgent first: overdue, then closest to the credit limit."""
    customers = customers or D.load()["customers"]
    rows = []
    for cid in customers:
        b = balance(cid, customers)
        used = b["outstanding"] / b["credit_limit"] if b["credit_limit"] else 0
        if b["overdue_days"] > 30:
            action, tone = "Hold new orders. Ask for payment first.", "bad"
        elif b["overdue_days"] > 0:
            action, tone = "Send a payment reminder.", "warn"
        elif used >= 0.9:
            action, tone = "Close to the credit limit. Ask for a payment before the next big order.", "warn"
        else:
            action, tone = "In good standing.", "ok"
        rows.append(dict(b, used_pct=round(used * 100), action=action, tone=tone, language=customers[cid]["language"]))
    rows.sort(key=lambda r: (-r["overdue_days"], -r["used_pct"]))
    return rows


def reset():
    """Demo reset: forget invoices, payments and fulfilments recorded here (the starting balances stay)."""
    con = D._db()
    for t in ("invoices", "payments", "fulfilments"):
        con.execute(f"DELETE FROM {t}")
    con.commit()
    con.close()
