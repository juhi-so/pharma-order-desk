"""The distributor's order book: checklist, edits, confirm, hold overrides, autopilot, cancel.
python scripts/test_orders.py   (offline)"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "t.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "l.json")

from desk import data as D, ledger, orders as O  # noqa: E402
from desk.agent import get_data  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

d = get_data()
sie = SIE(force_offline=True)
ok = bad = 0


def check(label, cond, extra=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + label + (f"   {extra}" if extra and not cond else ""))


def sample(oid):
    return next(o for o in d["orders"] if o["order_id"] == oid)


def new(oid):
    s = sample(oid)
    return O.create(s["customer_id"], s["channel"], sample=s, sie=sie, source_label="test")


def raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except (ValueError, KeyError) as e:
        return str(e)
    return None


# ---- a clean text order becomes an English checklist
oid = new("O01")
v = O.view(oid)
check("order gets an id and waits for the owner", oid.startswith("ORD-") and v["status"] == "needs_check")
check("checklist is in English with exact name and SKU",
      all(x["name"] and x["sku"] and x["qty"] for x in v["lines"] if x["status"] == "ok"))
check("confirmation text names SKU and units", "[" in v["confirmation_text"] and "strips" in v["confirmation_text"])
check("no chemist-language text in the confirmation", "Bhaiya" not in v["confirmation_text"])
check("ready flag when nothing is open", v["ready"] == (v["open_count"] == 0))

# ---- confirm -> invoice, delivery, balance
bal0 = ledger.balance(v["customer_id"])["outstanding"]
out = O.confirm(oid, sie=sie)
v2 = O.view(oid)
check("confirm moves the order to Confirmed", v2["status"] == "confirmed")
check("confirm raises an invoice and a delivery day", bool(v2["fulfilment"]) and bool(v2["fulfilment"]["delivery_on"]))
check("balance went up by the invoice", ledger.balance(v["customer_id"])["outstanding"] > bal0)
check("cannot confirm twice", raises(O.confirm, oid, sie=sie) is not None)
check("confirmed order appears in the orders list", any(r["order_id"] == oid for r in O.list_orders(["confirmed"])))
check("confirmed order appears under deliveries", any(o["order_id"] == oid for day in O.deliveries() for o in day["orders"]))
check("confirmation text now carries delivery and due dates", "Delivery:" in v2["confirmation_text"])

# ---- cancel takes the invoice back
O.cancel(oid)
check("cancel restores the balance", abs(ledger.balance(v["customer_id"])["outstanding"] - bal0) < 0.01)
check("cancelled order leaves deliveries", not any(o["order_id"] == oid for day in O.deliveries() for o in day["orders"]))
check("cancel is only for confirmed orders", raises(O.cancel, oid) is not None)

# ---- unclear line must be fixed before confirming (O03 / O11 style)
for tid in ("O11", "O12", "O02", "O04", "O09"):
    t = new(tid)
    tv = O.view(t)
    if tv["open_count"]:
        check(f"{tid}: cannot confirm with an open line", raises(O.confirm, t, sie=sie) is not None)
        line = next(x for x in tv["lines"] if x["status"] in ("check", "not_found", "missing_qty", "replace_offer"))
        if line["status"] == "check" and line["options"]:
            O.edit(t, "choose", key=line["key"], sku=line["options"][0]["sku"], sie=sie)
            tv2 = O.view(t)
            check(f"{tid}: choosing a medicine counts as an edit", tv2["edits"] == 1)
        break
else:
    check("found an order with an open line", False)

# ---- add, qty change, remove
t = new("O01")
cat = d["catalogue"]
other = next(s for s in cat if s not in {x["sku"] for x in O.view(t)["lines"]})
O.edit(t, "add", sku=other, qty=7, sie=sie)
tv = O.view(t)
added = [x for x in tv["lines"] if x["sku"] == other]
check("owner can add a medicine", bool(added) and added[0]["qty"] == 7)
O.edit(t, "qty", key=added[0]["key"], qty=9, sie=sie)
check("owner can change a quantity", next(x for x in O.view(t)["lines"] if x["sku"] == other)["qty"] == 9)
O.edit(t, "remove", key=added[0]["key"], sie=sie)
check("owner can remove a line", all(x["sku"] != other for x in O.view(t)["lines"]))
check("every edit is counted", O.view(t)["edits"] == 3)
check("bad quantity refused", raises(O.edit, t, "qty", key=O.view(t)["lines"][0]["key"], qty=0) is not None)
O.reject(t)
check("rejected order cannot be confirmed", raises(O.confirm, t, sie=sie) is not None)
check("rejected order cannot be edited", raises(O.edit, t, "qty", key="x", qty=1) is not None)

# ---- holds: licence hold never overridable, other holds need explicit override
held = None
for s in d["orders"]:
    t = O.create(s["customer_id"], s["channel"], sample=s, sie=sie)
    tv = O.view(t)
    if tv["hold"]["active"]:
        held = (s["order_id"], t, tv)
        check(f"{s['order_id']}: hold shown with a reason", bool(tv["reasons"]))
        if tv["hold"]["can_override"] and tv["open_count"] == 0:
            check("hold needs explicit override", raises(O.confirm, t, sie=sie) is not None)
            O.confirm(t, sie=sie, override=True)
            check("override confirms and is noted", O.view(t)["status"] == "confirmed")
        elif not tv["hold"]["can_override"]:
            check("licence hold cannot be overridden", raises(O.confirm, t, sie=sie, override=True) is not None)
    if held and held[0] != s["order_id"]:
        break

# ---- autopilot
D_ = D
O.clear_orders()
cid = "C001"
S = O.get_settings()
_q = iter(range(3, 400, 5))   # a fresh quantity each time, so no order looks like a duplicate
check("autopilot is off by default", not S["autopilot"])
for i in range(5):
    t = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
    check(f"autopilot off: order {i + 1} waits", O.view(t)["status"] == "needs_check")
    O.confirm(t, sie=sie)
check("streak counts clean confirmations", O.get_settings()["streaks"].get(cid) == 5, str(O.get_settings()["streaks"]))
t = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
check("still waits when switched off even with a streak", O.view(t)["status"] == "needs_check")
O.reject(t)
check("a rejection resets the streak", O.get_settings()["streaks"].get(cid) == 0)
O.set_settings(autopilot=True, after=3)
for i in range(3):
    t = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
    check(f"autopilot on, streak {i}: asks", O.view(t)["status"] == "needs_check")
    O.confirm(t, sie=sie)
t = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
check("after enough clean confirmations a clean order is confirmed by autopilot",
      O.view(t)["status"] == "confirmed" and O.view(t)["confirmed_by"] == "autopilot")
check("autopilot order has an invoice and delivery", bool(O.view(t)["fulfilment"]))
sv = O.view(t)
# an edit breaks the streak
t2 = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
check("autopilot confirms the next clean one too", O.view(t2)["status"] == "confirmed")
O.set_settings(after=2)
O.reset_trust()
check("reset clears trust", not O.get_settings()["streaks"])
t3 = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
check("no trust, no autopilot", O.view(t3)["status"] == "needs_check")
O.confirm(t3, sie=sie)
check("voice and photo are never autopiloted",
      O.view(O.create("C002", "voice", sample=sample("O05"), sie=sie))["status"] != "confirmed")
O.set_settings(autopilot=True, after=1, max_value=15000)
_w = O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie)
if O.view(_w)["status"] != "confirmed":
    O.confirm(_w, sie=sie)
check("trusted chemist: a small clean order is autopiloted", O.view(O.create(cid, "text", raw=f"Dolo 650 ke {next(_q)} patte", sie=sie))["confirmed_by"] == "autopilot")
big = O.create(cid, "text", raw="Augmentin 625 ke 400 strip", sie=sie)
check("large order waits even for a trusted chemist", O.view(big)["status"] != "confirmed")
check("an unclear order is never autopiloted", O.view(O.create(cid, "text", raw="Pan ke 5 patte", sie=sie))["status"] != "confirmed")

# ---- duplicate detection uses the order book
O.clear_orders()
O.set_settings(autopilot=False)
a = O.create(cid, "text", raw="Dolo 650 ke 5 patte", sie=sie)
b = O.create(cid, "text", raw="Dolo 650 ke 5 patte", sie=sie)
check("second identical order is flagged as a possible duplicate",
      any("duplicate" in r.lower() for r in O.view(b)["reasons"]), str(O.view(b)["reasons"]))

# ---- guards for wrong input
check("unknown chemist refused", raises(O.create, "C999", "text", raw="Dolo 5") is not None)
check("empty text refused", raises(O.create, cid, "text", raw="  ") is not None)
check("chemist message is guarded", O.view(a)["chemist_message"]["guard_passed"])

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
