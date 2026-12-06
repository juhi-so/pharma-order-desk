"""What happens when the owner presses Approve: invoice, delivery date, confirmation message.

Approving does four things, all written down so the owner can see them:
  1. raises an invoice for what is actually shipping (partial lines and held lines are not billed),
  2. picks the delivery day from the chemist's route (desk/delivery.py),
  3. drafts the confirmation to the chemist in their language and runs it through the guard,
  4. updates the chemist's balance, so the next order sees the new credit position.
Rejecting records the decision and nothing else.
"""
import json
from datetime import datetime, timedelta

from . import data as D
from . import ledger
from .delivery import next_delivery
from .replies import confirmation
from .sie_io import SIE, policy_check


def shipping_items(result, catalogue):
    """(brand, qty, value) for every line that really ships. Replacements count under their own name and price."""
    items = []
    for l in result["lines"]:
        sb = l.get("substitute")
        if sb and sb.get("answer") == "yes":
            filled = (sb.get("allocation") or {}).get("filled", 0)
            if filled:
                items.append((sb["brand"], filled, filled * catalogue[sb["sku"]]["ptr"]))
            continue
        a, m = l.get("allocation"), l["match"]
        if m["status"] == "matched" and a and a.get("filled"):
            items.append((m["brand"], a["filled"], a["filled"] * catalogue[m["sku"]]["ptr"]))
    return items


def decide(order_id, status, sie=None, now=None, who="owner"):
    """Approve or reject a queued order. Returns what happened."""
    if status not in ("approved", "rejected"):
        raise ValueError("status must be approved or rejected")
    rows = {r[0]: r for r in D.list_approvals()}
    if order_id not in rows:
        raise KeyError(f"No queued order {order_id}")
    _, cid, decision, value, current, rj, _ = rows[order_id]
    if current != "pending":
        raise ValueError(f"{order_id} was already {current}.")
    if status == "rejected":
        D.decide_approval(order_id, "rejected", who)
        return dict(order_id=order_id, status="rejected")

    d = D.load()
    cust = d["customers"][cid]
    result = json.loads(rj)
    now = now or datetime.now()
    items = shipping_items(result, d["catalogue"])
    amount = round(sum(v for _, _, v in items), 2)
    slot = next_delivery(cust["city"], now, d["rules"])
    due = slot["date"] + timedelta(days=d["rules"]["payment"]["credit_days"])
    message = confirmation(cust, [(b, q) for b, q, _ in items], slot["label"])
    sie = sie or SIE(force_offline=True)
    g = sie.guard(message)
    problems = policy_check(message, "approved", kind="confirmation")
    guard = dict(model_verdict=g["verdict"], model_source=g["source"], policy_problems=problems,
                 passed=(g["verdict"] == "safe" and not problems))

    if amount:
        ledger.add_invoice(order_id, cid, amount, now.date(), slot["date"], due)
    con = D._db()
    con.execute("INSERT OR REPLACE INTO fulfilments VALUES (?,?,?,?,?,?,?,?,?)",
                (order_id, cid, str(slot["date"]), slot["reason"], amount, str(due), message,
                 json.dumps(guard), D._now()))
    con.commit()
    con.close()
    D.decide_approval(order_id, "approved", who)
    return dict(order_id=order_id, status="approved", **fulfilment(order_id))


def fulfilment(order_id):
    con = D._db()
    r = con.execute("SELECT delivery_on, delivery_reason, invoice_amount, due_on, message, guard_json, approved_at "
                    "FROM fulfilments WHERE order_id=?", (order_id,)).fetchone()
    con.close()
    if not r:
        return None
    return dict(delivery_on=r[0], delivery_reason=r[1], invoice_amount=r[2], due_on=r[3], message=r[4],
                guard=json.loads(r[5]), approved_at=r[6])


def cancel(order_id, who="owner"):
    """Take back a confirmed order before it is delivered: the invoice is removed and the balance falls back."""
    con = D._db()
    r = con.execute("SELECT delivery_on FROM fulfilments WHERE order_id=?", (order_id,)).fetchone()
    if not r:
        con.close()
        raise KeyError(f"{order_id} is not a confirmed order")
    if r[0] <= str(datetime.now().date()):
        con.close()
        raise ValueError("This order's delivery day has arrived; it cannot be cancelled here.")
    con.execute("DELETE FROM invoices WHERE order_id=?", (order_id,))
    con.execute("DELETE FROM fulfilments WHERE order_id=?", (order_id,))
    con.execute("UPDATE approvals SET status='cancelled', decided_by=?, decided_at=? WHERE order_id=?",
                (who, D._now(), order_id))
    con.commit()
    con.close()
