"""Products, stores, invoices, printable invoice and CSV export.  python scripts/test_books.py"""
import csv
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "t.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "l.json")

from desk import books as B, ledger, orders as O  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

sie = SIE(force_offline=True)
ok = bad = 0


def check(label, cond, extra=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + label + (f"   {extra}" if extra and not cond else ""))


p = B.products()
check("26 medicines with stock, batch and expiry", len(p) == 26 and all(x["batch"] and x["expiry"] for x in p))
check("every medicine carries its short names", all(len(x["aliases"]) >= 2 for x in p))
check("status flags are one of three", {x["flag"] for x in p} <= {"OK", "Running low", "Expires soon"})
s = B.customers()
check("8 stores with credit and licence", len(s) == 8 and all(x["licence_no"] for x in s))
check("an expired licence is shown as expired", any(not x["licence_ok"] for x in s))
check("no invoices before any order is confirmed", B.invoices() == [])

a = O.create("C001", "text", raw="Dolo 650 ke 20 patte", sie=sie)
O.confirm(a, sie=sie)
inv = B.invoices()
check("confirming an order raises one invoice", len(inv) == 1 and inv[0]["order_id"] == a and inv[0]["status"] == "Open")
check("invoice amount equals the order value", abs(inv[0]["amount"] - 20 * 26.0) < 0.01)
page = B.invoice_html(a)
check("printable invoice names the store, ID and units", "Shree Sai Medical" in page and "MED001" in page and "Dolo 650" in page)
check("printable invoice escapes text", "<script" not in page)
ledger.record_payment("C001", 42000 + 520)
check("payment beyond the old balance pays the invoice", B.invoices()[0]["status"] == "Paid")
ledger.reset()
b = O.create("C001", "text", raw="Dolo 650 ke 25 patte", sie=sie)
O.confirm(b, sie=sie)
ledger.record_payment("C001", 1000)
check("a small payment goes to the old balance, not the invoice", B.invoices()[0]["status"] in ("Open", "Overdue"))
try:
    B.invoice_html("ORD-9999")
    check("invoice for an unknown order is refused", False)
except KeyError:
    check("invoice for an unknown order is refused", True)

for kind in ("products", "customers", "invoices", "orders"):
    text = B.export_csv(kind)
    rows = list(csv.DictReader(io.StringIO(text)))
    check(f"CSV export of {kind} has a header and rows", len(rows) >= 1 and len(rows[0]) >= 5)
try:
    B.export_csv("secrets")
    check("unknown export refused", False)
except KeyError:
    check("unknown export refused", True)

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
