"""Delivery days, payments, invoices and the approve step.   python scripts/test_money.py   (offline)"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "t.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "l.json")

from desk import data as D, fulfil, ledger  # noqa: E402
from desk.agent import get_data, process  # noqa: E402
from desk.delivery import next_delivery  # noqa: E402
from desk.replies import confirmation, reminder  # noqa: E402
from desk.sie_io import SIE, policy_check  # noqa: E402
from desk.voice_cmd import interpret, parse_amount  # noqa: E402

d = get_data()
C, R = d["customers"], d["rules"]
sie = SIE(force_offline=True)
ok = bad = 0


def check(label, cond, extra=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + label + (f"   {extra}" if extra and not cond else ""))


def order(oid):
    return next(o for o in d["orders"] if o["order_id"] == oid)


# ---- delivery days (Mon 7 Dec 2026 is a Monday)
dl = lambda city, when: next_delivery(city, when, R)["label"]
check("Pune, Mon morning -> Wed (route Mon/Wed/Fri, next day is Tue)", dl("Pune", datetime(2026, 12, 7, 10)) == "Wed 09 Dec")
check("Pune, Mon after cut-off -> Wed", dl("Pune", datetime(2026, 12, 7, 15)) == "Wed 09 Dec")
check("Pune, Fri after cut-off -> Mon (Sunday skipped)", dl("Pune", datetime(2026, 12, 11, 15)) == "Mon 14 Dec")
check("Mumbai, Sat morning -> Mon (never Sunday)", dl("Mumbai", datetime(2026, 12, 12, 10)) == "Mon 14 Dec")
check("Mumbai, Mon morning -> Tue (next day)", dl("Mumbai", datetime(2026, 12, 7, 10)) == "Tue 08 Dec")
check("Nashik, Mon morning -> Tue", dl("Nashik", datetime(2026, 12, 7, 10)) == "Tue 08 Dec")
check("unknown city uses the default days", next_delivery("Goa", datetime(2026, 12, 7, 10), R)["label"] == "Tue 08 Dec")

# ---- balances start from the csv and change only through the ledger
b0 = ledger.balance("C003")
check("starting balance is the csv balance", b0["outstanding"] == C["C003"]["outstanding"] and b0["paid"] == 0)
r = process(order("O04"), sie)
check("O04 is held for credit before any payment", r["decision"] == "hold" and "credit limit" in " ".join(r["reasons"]))
check("a customer with no ledger entries is unchanged (same rules as the csv)",
      ledger.live_customer(C["C003"])["outstanding"] == C["C003"]["outstanding"])

# ---- a payment lifts the credit hold
p = ledger.record_payment("C003", 50000, "UPI", note="test")
check("payment reduces outstanding", p["outstanding"] == C["C003"]["outstanding"] - 50000, p)
r = process(order("O04"), sie)
check("the same order is now accepted for approval", r["decision"] in ("accept", "partial", "needs_approval"), r["decision"])
check("replies still never show figures", not policy_check(r["reply"], r["decision"]))
try:
    ledger.record_payment("C003", 0, "UPI")
    check("zero payment refused", False)
except ValueError:
    check("zero payment refused", True)
try:
    ledger.record_payment("NOPE", 100)
    check("unknown chemist refused", False)
except ValueError:
    check("unknown chemist refused", True)

# ---- overdue clears only when payments cover the old balance
b = ledger.balance("C004")
check("C004 starts 41 days overdue", b["overdue_days"] == 41)
ledger.record_payment("C004", 30000, "Cash")
check("a part payment does not clear the overdue flag", ledger.balance("C004")["overdue_days"] == 41)
ledger.record_payment("C004", C["C004"]["outstanding"] - 30000, "Bank transfer")
b = ledger.balance("C004")
check("paying the old balance clears it", b["overdue_days"] == 0 and b["overdue_cleared"], b)
r = process(order("O08"), sie)
check("...but the expired licence still holds the order", r["decision"] == "hold" and "licence" in " ".join(r["reasons"]).lower())
check("overdue is no longer the reason", not any("overdue" in x for x in r["reasons"]), r["reasons"])

# ---- approve: invoice, delivery, confirmation, balance
r = process(order("O01"), sie)
D.queue_for_approval(r)
before = ledger.balance("C001")["outstanding"]
out = fulfil.decide("O01", "approved", sie, now=datetime(2026, 12, 7, 10))
check("approved", out["status"] == "approved")
check("delivery is the next Pune route day", out["delivery_on"] == "2026-12-09", out["delivery_on"])
check("invoice is the value of what ships", out["invoice_amount"] == r["order_value"], (out["invoice_amount"], r["order_value"]))
check("balance went up by the invoice", ledger.balance("C001")["outstanding"] == before + out["invoice_amount"])
check("due date is 30 days after delivery", out["due_on"] == "2027-01-08", out["due_on"])
check("confirmation passes the guard and says the date", out["guard"]["passed"] and "Wed 09 Dec" in out["message"])
check("confirmation shows no money figures", "₹" not in out["message"])
try:
    fulfil.decide("O01", "approved", sie)
    check("cannot approve twice", False)
except ValueError:
    check("cannot approve twice", True)
check("invoice is listed", ledger.invoices("C001")[0]["order_id"] == "O01")

# partial: only what ships is billed
r = process(order("O06"), sie)
D.queue_for_approval(r)
out = fulfil.decide("O06", "approved", sie, now=datetime(2026, 12, 7, 10))
shipped = sum(l["allocation"]["filled"] * d["catalogue"][l["match"]["sku"]]["ptr"] for l in r["lines"]
              if l["match"]["status"] == "matched" and l["allocation"] and l["allocation"]["filled"])
check("partial order bills only what ships", out["invoice_amount"] == shipped and out["invoice_amount"] < r["order_value"],
      (out["invoice_amount"], shipped, r["order_value"]))

# reject: nothing is billed
r = process(order("O03"), sie)
D.queue_for_approval(r)
inv_before = len(ledger.invoices("C005"))
out = fulfil.decide("O03", "rejected", sie)
check("reject records nothing in the ledger", out["status"] == "rejected" and len(ledger.invoices("C005")) == inv_before)

# a big approved order uses up headroom for the next one
b = ledger.balance("C001")
check("headroom = limit - outstanding", b["headroom"] == b["credit_limit"] - b["outstanding"])

# ---- dues screen and reminders
rows = ledger.dues()
check("dues lists every chemist, most urgent first", len(rows) == len(C) and rows[0]["overdue_days"] >= rows[-1]["overdue_days"])
check("reminder is in the chemist's language and passes the reminder policy",
      not policy_check(reminder(C["C002"], 18000, 0), "ask", kind="reminder") and "भरा" in reminder(C["C002"], 18000, 0))
check("a reminder would fail the order policy (figures) but is allowed as a reminder",
      policy_check(reminder(C["C001"], 42000), "ask") and not policy_check(reminder(C["C001"], 42000), "ask", kind="reminder"))

# ---- voice: payments and balance questions
check("amount words", parse_amount("bees hazaar rupaye") == 20000 and parse_amount("1.5 lakh") == 150000
      and parse_amount("₹20,000") == 20000 and parse_amount("2,50,000") == 250000 and parse_amount("वीस हजार") == 20000)
r = interpret("Apna Chemist ne bees hazaar UPI se diye", C)
check("'Apna Chemist ne bees hazaar UPI se diye' -> payment of 20000 by UPI from C007",
      r["intent"] == "payment" and r["payment"] == dict(amount=20000.0, mode="UPI") and r["customer"]["customer_id"] == "C007", r)
r = interpret("गजानन मेडिकल्स कडून वीस हजार रुपये रोख मिळाले", C)
check("Marathi payment", r["intent"] == "payment" and r["payment"]["amount"] == 20000 and r["payment"]["mode"] == "Cash"
      and r["customer"]["customer_id"] == "C002", r)
check("an order is still an order", interpret("Apna Chemist ka order hai Dolo 650 bees patte", C)["intent"] == "order")
check("a balance question", interpret("Om chemist ka kitna baaki hai", C)["intent"] == "balance")
check("'approve' by voice is still refused", interpret("approve kar do", C)["intent"] == "approve")
check("a payment with no amount asks for it", interpret("Samarth Medico ne payment diya", C)["payment"]["amount"] is None)

# ---- compared with what this chemist normally does
def run(oid, cid, raw):
    return process(dict(order_id=oid, customer_id=cid, channel="text", language="Hinglish", raw=raw), sie)


r = run("X1", "C007", "Combiflam 500 patte")
check("a quantity far above the chemist's usual goes to priority review",
      r["decision"] == "needs_approval" and any("far above" in x for x in r["reasons"]), r["reasons"])
r = run("X2", "C007", "Combiflam 40 patte")
check("a normal quantity is accepted as before", r["decision"] == "accept", r["decision"])
D.queue_for_approval(r)
r = run("X3", "C007", "Combiflam 40 patte")
check("the same lines again are flagged as a possible duplicate",
      r["decision"] == "needs_approval" and any("Possible duplicate" in x for x in r["reasons"]), r["reasons"])
r = run("X4", "C007", "Combiflam 30 patte")
check("different quantities are not a duplicate", not any("Possible duplicate" in x for x in r["reasons"]))
r = run("X5", "C008", "Combiflam 40 patte")
check("another chemist's order is not a duplicate", not any("Possible duplicate" in x for x in r["reasons"]))
r = run("X2", "C007", "Combiflam 40 patte")
check("the order itself is never its own duplicate", not any("Possible duplicate" in x for x in r["reasons"]))

# ---- near matches are asked about, not accepted
from desk.match import match  # noqa: E402
m = lambda q: match(q, d["catalogue"], R["match"])["status"]
check("Montair LC is accepted when written right", m("Montair LC") == "matched")
check("a one-letter typo is still accepted", m("Montair LK") in ("matched", "ask"))
check("a different first word is not accepted ('Montex LC' is not Montair)", m("Montex LCD") != "matched")

# ---- digest
from desk.digest import digest  # noqa: E402
g = digest()
check("digest counts the queue and invoices", g["waiting"]["count"] >= 1 and g["invoiced"] > 0, g)
check("digest lists a scheduled delivery with the chemist's name",
      any(o["customer"] for x in g["deliveries"] for o in x["orders"]))
check("digest flags chemists who need attention", any(a["name"] == "Om Chemist & Druggist" for a in g["attention"]), g["attention"])

# ---- reset
ledger.reset()
check("demo reset restores the starting balances", ledger.balance("C003")["outstanding"] == C["C003"]["outstanding"])

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
