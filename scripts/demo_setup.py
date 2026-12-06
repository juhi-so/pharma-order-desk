"""Get the app into a clean, populated state for recording the demo.

    python scripts/demo_setup.py            reset, then load demo data
    python scripts/demo_setup.py --empty    reset only (empty order book, empty ledger)
    python scripts/demo_setup.py --keep-learned   keep the short forms the owner has taught the agent

What it does
  1. Clears the order book, invoices, payments, approvals and the trust counters.
  2. Forgets the short forms learned so far (so "Electrol" is asked about again on camera).
  3. Loads demo data so the Orders, Invoices, Deliveries, Payments and Overview pages are not empty:
     - a dozen confirmed typed orders across five chemists (raised through the real confirm path, so the
       invoices, delivery slots and balances are real),
     - four payments from chemists,
     - Shree Sai Medical has 5 clean confirmations in a row, so Autopilot can be shown in one step.
  It does NOT touch the chemists used in the five demo cases in a way that changes their outcome:
  Om Chemist (credit hold), Janseva Pharmacy (licence hold) and Apna Chemist (overdue, reorder) are left alone.

Stop the app first (uvicorn / run_app.bat), run this, start it again.
"""
import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import data as D  # noqa: E402
from desk import ledger, orders  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--empty", action="store_true", help="reset only, load no demo data")
ap.add_argument("--keep-learned", action="store_true", help="keep learned short forms")
args = ap.parse_args()

# ---- 1. reset -------------------------------------------------------------------------------
orders.clear_orders()
orders.set_settings(autopilot=False, after=5, max_value=15000)
lp = D.learned_path() if hasattr(D, "learned_path") else Path(os.environ.get("DESK_LEARNED_PATH") or D.DATA / "learned_aliases.json")
if not args.keep_learned and Path(lp).exists():
    Path(lp).unlink()
print("Reset: order book, invoices, payments, trust counters" + ("" if args.keep_learned else ", learned short forms"))
if args.empty:
    sys.exit(0)

# ---- 2. demo data ---------------------------------------------------------------------------
d = D.load()
names = {c["name"]: cid for cid, c in d["customers"].items()}


def cid_of(fragment):
    return next(cid for n, cid in names.items() if fragment.lower() in n.lower())


SIE_OFFLINE = SIE(force_offline=True)   # typed orders: no model call needed

# (chemist, order text). Quantities differ so none of these is flagged as a repeat of another.
SEED = [
    ("Shree Sai", "Dolo 650 ke 25 patte, Cetzine 12 patte aur Becosules 18 patte"),
    ("Shree Sai", "Dolo 650 - 30, Shelcal 500 - 10, Cetzine - 8"),
    ("Shree Sai", "Crocin Advance 20 strips, Becosules 14 strips"),
    ("Shree Sai", "Dolo 650 ke 22 patte aur Telma 40 ke 6 patte"),
    ("Shree Sai", "Cetzine 16 patte, Dolo 650 28 patte"),
    ("Gajanan", "Pantop 40 ke 15 patte aur Dolo 650 ke 24 patte"),
    ("Gajanan", "Crocin Advance 12 patte, Cetzine 9 patte"),
    ("Vardhaman", "Telma 40 ke 14 patte, Glycomet GP 2 ke 12 patte"),
    ("Vardhaman", "Azee 500 ke 7 patte aur Dolo 650 ke 18 patte"),
    ("Samarth", "Becosules 20 patte, Dolo 650 17 patte"),
    ("Samarth", "Pantop 40 ke 11 patte"),
    ("Lifeline", "Dolo 650 - 26, Becosules - 13"),
]

made = 0
for who, text in SEED:
    cid = cid_of(who)
    try:
        oid = orders.create(cid, "text", raw=text, sie=SIE_OFFLINE, source_label="demo data")
        v = orders.view(oid)
        if v["open_count"] or v["hold"]["active"] or not any(x["ships"] for x in v["lines"]):
            print(f"  skipped (needs a decision): {who}: {text}")
            orders.cancel(oid, "demo setup") if v["status"] in ("needs_check", "on_hold") else None
            continue
        orders.confirm(oid, sie=SIE_OFFLINE, who="owner")
        made += 1
    except Exception as e:  # never stop the demo setup for one order
        print(f"  skipped: {who}: {text} ({e})")
print(f"Loaded {made} confirmed orders with invoices and delivery slots.")

# a few payments so Payments & dues has history
today = date.today()
PAY = [("Shree Sai", 4000, "UPI", "demo-UPI-1001", 6), ("Gajanan", 2500, "NEFT", "demo-NEFT-2002", 4),
       ("Vardhaman", 3000, "UPI", "demo-UPI-1003", 3), ("Samarth", 1500, "Cash", "", 2)]
for who, amt, mode, ref, days_ago in PAY:
    try:
        ledger.record_payment(cid_of(who), amt, mode=mode, ref=ref, note="demo data",
                              paid_on=(today - timedelta(days=days_ago)).isoformat(), by="owner")
    except Exception as e:
        print(f"  payment skipped: {who} ({e})")
print(f"Recorded {len(PAY)} payments.")

s = orders.get_settings()
print(f"\nAutopilot: {'ON' if s['autopilot'] else 'off'} (needs {s['after']} clean confirmations per chemist)")
print("Clean confirmations so far:", {d['customers'][k]['name']: v for k, v in s["streaks"].items()})
print("\nReady. Start the app and follow DEMO.md. Paste-ready inputs are in data/demo/DEMO_INPUTS.md.")
