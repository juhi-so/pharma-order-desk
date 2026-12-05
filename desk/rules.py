"""Business rules: stock, expiry, licence, credit. Pure functions, no model calls.

Every outcome carries a plain-words reason so the owner can see why.
"""
from datetime import timedelta

from .data import TODAY


def allocate(sku, qty, stock, catalogue, rules):
    """Decide what can be shipped for one line. Returns dict(status, filled, short, reason)."""
    s = stock.get(sku)
    min_days = rules["min_shelf_life_days"]
    if not s or s["qty"] <= 0:
        return dict(status="out_of_stock", filled=0, short=qty, reason="Out of stock.")
    days_left = (s["expiry"] - TODAY).days
    if days_left < min_days:
        return dict(status="held_expiry", filled=0, short=qty,
                    reason=f"Only batch {s['batch']} is in stock and it expires in {days_left} days "
                           f"(rule: at least {min_days} days).")
    if s["qty"] >= qty:
        return dict(status="ok", filled=qty, short=0, reason=f"Batch {s['batch']}, {days_left} days of shelf life.")
    return dict(status="partial", filled=s["qty"], short=qty - s["qty"],
                reason=f"Only {s['qty']} strips in stock (batch {s['batch']}); {qty - s['qty']} backordered.")


def order_checks(customer, lines, catalogue, rules):
    """Order level checks. Returns (blocks, notes). A block holds the whole order."""
    blocks, notes = [], []
    lic = rules["licence"]
    expired = customer["licence_expiry"] < TODAY
    if expired and lic["hold_if_licence_expired"]:
        h1 = [l for l in lines if catalogue[l["sku"]]["schedule"] == "H1"]
        why = (f"Drug licence {customer['licence_no']} expired on {customer['licence_expiry']}."
               + (" Order includes a Schedule H1 drug." if h1 else ""))
        blocks.append(dict(code="licence_expired", reason=why))

    value = sum(catalogue[l["sku"]]["ptr"] * l["qty"] for l in lines)
    credit = rules["credit"]
    if credit["hold_if_over_limit"] and customer["outstanding"] + value > customer["credit_limit"]:
        blocks.append(dict(
            code="over_credit_limit",
            reason=f"Outstanding {customer['outstanding']:.0f} + this order {value:.0f} is above the "
                   f"credit limit {customer['credit_limit']:.0f}."))
    if customer["max_days_overdue"] > credit["hold_if_max_days_overdue_gt"]:
        blocks.append(dict(
            code="overdue",
            reason=f"Has an invoice {customer['max_days_overdue']} days overdue "
                   f"(rule: hold above {credit['hold_if_max_days_overdue_gt']} days)."))
    elif customer["max_days_overdue"] > 0:
        notes.append(f"Has an invoice {customer['max_days_overdue']} days overdue, under the hold limit.")

    if value > credit["needs_approval_if_order_value_gt"]:
        notes.append(f"High value order ({value:.0f}), above {credit['needs_approval_if_order_value_gt']}: "
                     "owner approval flagged as priority.")
    return blocks, notes, value
