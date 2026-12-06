"""One screen for the owner: what needs attention today. No model, just the records."""
from collections import Counter

from . import data as D
from . import ledger


def digest(customers=None):
    customers = customers or D.load()["customers"]
    total, by = D.history_counts()
    con = D._db()
    waiting = con.execute("SELECT COUNT(*), COALESCE(SUM(value),0) FROM approvals WHERE status='pending'").fetchone()
    approved = con.execute("SELECT COUNT(*) FROM approvals WHERE status='approved'").fetchone()[0]
    invoiced = con.execute("SELECT COALESCE(SUM(amount),0) FROM invoices").fetchone()[0]
    received = con.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0]
    deliveries = con.execute("SELECT f.delivery_on, f.customer_id, f.order_id FROM fulfilments f ORDER BY f.delivery_on").fetchall()
    unmatched = con.execute("SELECT query, match_status FROM lines WHERE match_status IN ('ask','no_match')").fetchall()
    con.close()
    by_day = {}
    for day, cid, oid in deliveries:
        by_day.setdefault(day, []).append(dict(order_id=oid, customer=customers.get(cid, {}).get("name", cid)))
    attention = [dict(name=r["name"], action=r["action"], outstanding=r["outstanding"], overdue_days=r["overdue_days"])
                 for r in ledger.dues(customers) if r["tone"] != "ok"][:4]
    top_unclear = Counter(q.strip().lower() for q, _ in unmatched).most_common(5)
    return dict(
        orders_handled=total, by_decision=by, waiting=dict(count=waiting[0], value=waiting[1]),
        approved=approved, invoiced=round(invoiced, 2), received=round(received, 2),
        deliveries=[dict(day=k, orders=v) for k, v in by_day.items()],
        attention=attention, unclear_names=[dict(name=n, times=c) for n, c in top_unclear])
