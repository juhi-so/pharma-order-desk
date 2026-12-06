"""Print the owner's digest.   python scripts/digest.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk.digest import digest  # noqa: E402

g = digest()
print(f"Orders handled: {g['orders_handled']}  " + "  ".join(f"{k}: {v}" for k, v in g["by_decision"].items()))
print(f"Waiting for you: {g['waiting']['count']} orders worth Rs {g['waiting']['value']:,.0f}")
print(f"Approved: {g['approved']}   invoiced Rs {g['invoiced']:,.0f}   payments received Rs {g['received']:,.0f}")
for dd in g["deliveries"]:
    print(f"Delivery {dd['day']}: " + ", ".join(o["customer"] for o in dd["orders"]))
for a in g["attention"]:
    print(f"Needs attention: {a['name']} (owes Rs {a['outstanding']:,.0f}, {a['overdue_days']} days overdue): {a['action']}")
for u in g["unclear_names"]:
    print(f"Names it keeps asking about: {u['name']} ({u['times']}x)")
