"""Business overview: sample history, live orders added on top, ledger untouched.  python scripts/test_overview.py"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "t.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "l.json")

from desk import ledger, orders as O, overview as V  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

ok = bad = 0


def check(label, cond, extra=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + label + (f"   {extra}" if extra and not cond else ""))


before = {c: ledger.balance(c)["outstanding"] for c in ("C001", "C002", "C003")}
o1 = V.overview()
check("six months of sample history", o1["history_rows"] > 1500, o1["history_rows"])
check("history is labelled as sample data", "sample" in o1["sample_note"].lower())
check("six monthly bars", len(o1["monthly"]) == 6)
check("top lists are filled", len(o1["top_medicines"]) >= 5 and len(o1["top_stores"]) >= 5)
check("sample history never touches balances", before == {c: ledger.balance(c)["outstanding"] for c in before})
o2 = V.overview()
check("same sample data every time", o1["kpis"] == o2["kpis"] and o1["monthly"] == o2["monthly"])
check("low-stock rows carry a suggested buy", all(x["suggested_reorder"] > 0 for x in o1["low_stock"]))
check("expiry list is sorted soonest first", [x["expiry_days"] for x in o1["expiring"]] == sorted(x["expiry_days"] for x in o1["expiring"]))
check("ageing buckets add up to the amount owed", abs(sum(a["amount"] for a in o1["ageing"]) - o1["kpis"]["owed"]) <= 3)

oid = O.create("C001", "text", raw="Dolo 650 ke 20 patte", sie=SIE(force_offline=True))
w = V.overview()["kpis"]
check("an order waiting is counted as waiting", w["waiting"] == 1 and w["confirmed_here"] == 0)
O.confirm(oid, sie=SIE(force_offline=True))
c = V.overview()["kpis"]
check("a confirmed order shows up in the overview at once", c["confirmed_here"] == 1 and c["confirmed_here_value"] > 0)
check("sales rose by the confirmed order", c["sales_30"] > o1["kpis"]["sales_30"])
O.clear_orders()
check("clearing the demo orders keeps the sample history", V.overview()["history_rows"] == o1["history_rows"])

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
