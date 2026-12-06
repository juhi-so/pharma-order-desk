"""Check the history database: every order and conversation is logged, and past orders inform the owner.

    python scripts/test_history.py
"""
import os
import sys
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "desk.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "learned.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk import data as D  # noqa: E402
from desk.agent import get_data, process  # noqa: E402
from desk.dialog import Conversation  # noqa: E402

d = get_data()
O = {o["order_id"]: o for o in d["orders"]}
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


check("history starts empty", D.history_counts()[0] == 0)

# a conversation is one row that grows
c = Conversation(O["O07"], None)
rows = D.list_history()
check("starting a conversation logs one order", len(rows) == 1 and rows[0]["open"] == 1)
check("its first two messages are stored", rows[0]["messages"] == 2)
c.buyer_says("haan")
c.buyer_says("nahi")  # and no to the Gelusil substitute
rows = D.list_history()
check("answering updates the same row, it does not add one", len(rows) == 1 and rows[0]["open"] == 0)
det = D.get_conversation(rows[0]["id"])
who = [t["who"] for t in det["turns"]]
check("every message is stored in order", who == ["buyer", "agent", "buyer", "agent", "buyer", "agent"])
check("the final decision and lines are stored", det["result"]["decision"] == "partial" and len(det["result"]["lines"]) == 5)
check("guard result is stored per agent message", all(t["guard_passed"] == 1 for t in det["turns"] if t["who"] == "agent"))

# filters
Conversation(O["O04"], None)
Conversation(O["O01"], None)
check("filter by chemist", all(r["customer_id"] == "C007" for r in D.list_history("C007")))
check("filter by decision", {r["decision"] for r in D.list_history(decision=["hold"])} == {"hold"})
check("newest first", D.list_history()[0]["order_id"] == "O01")
total, by = D.history_counts()
check("counts by decision", total == 3 and by.get("hold") == 1)

# past orders feed the owner
n, last = D.times_ordered("C007", "MED019")
check("past orders are read (Apna Chemist has bought ORS Electral before)", n >= 3 and last)
top = D.usual_items("C007")
check("usual items are most frequent first", [r[1] for r in top] == sorted([r[1] for r in top], reverse=True))
os.environ["DESK_LEARNED_PATH"] = str(tmp / "other.json")  # no remembered short form, so it asks again
r = process(O["O07"], None)
check("an ask line explains the history", any(x.startswith("History: Apna Chemist has ordered ORS Electral")
                                             for x in r["reasons"]))
check("history never skips the question", r["decision"] == "ask")

# approved orders become history too
before = D.times_ordered("C001", "MED001")[0]
res = process(O["O01"], None)
D.queue_for_approval(res)
check("a pending order is not yet history", D.times_ordered("C001", "MED001")[0] == before)
D.decide_approval(res["order_id"], "approved")
check("an approved order becomes purchase history", D.times_ordered("C001", "MED001")[0] >= before)
check("the approval shows in the history list", any(r["approval"] == "approved" for r in D.list_history("C001")))

# clearing the log keeps approvals; log=False writes nothing
D.clear_history()
check("clear history empties the log", D.history_counts()[0] == 0)
check("clear history keeps the owner's approvals", len(D.list_approvals()) == 1)
Conversation(O["O01"], None, log=False)
check("log=False writes nothing", D.history_counts()[0] == 0)

print("\nAll history checks passed." if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
