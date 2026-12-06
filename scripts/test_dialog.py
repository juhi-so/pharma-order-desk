"""The agent asks, the buyer answers: check the conversation loop (offline, no keys needed).

    python scripts/test_dialog.py
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp())
os.environ["DESK_LEARNED_PATH"] = str(_tmp / "learned.json")
os.environ["DESK_DB_PATH"] = str(_tmp / "desk.db")  # never touch the real history
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk.agent import get_data  # noqa: E402
from desk.dialog import Conversation, classify  # noqa: E402

d = get_data()
O = {o["order_id"]: o for o in d["orders"]}
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def skus(c):
    return sorted(l["match"]["sku"] for l in c.result["lines"] if l["match"]["status"] == "matched")


def finish(c):
    """Decline any substitute the agent offers, so a test can look at the plain order."""
    while c.open and (c.target() or {}).get("substitute"):
        c.buyer_says("nahi")


def forget():
    p = Path(os.environ["DESK_LEARNED_PATH"])
    if p.exists():
        p.unlink()


# --- reading the buyer's reply
check("haan is yes", classify("Haan ji")[0] == "yes")
check("होय is yes", classify("होय")[0] == "yes")
check("नाही is no", classify("नाही")[0] == "no")
check("'nahi, Pantop 40' is no with a correction", classify("nahi, Pantop 40") == ("no", "pantop 40"))
check("chhodo is skip", classify("chhodo")[0] == "skip")

# --- yes to a single suggestion, then remembered
forget()
c = Conversation(O["O07"], None)
check("O07 starts with one open question", c.open and c.result["decision"] == "ask")
c.buyer_says("haan")
check("yes accepts the suggestion", "MED019" in skus(c))
check("the next question is the Digene substitute, one at a time", c.open and c.target()["substitute"])
finish(c)
check("declining the substitute keeps the expiry hold on Digene", not c.open and c.result["decision"] == "partial")
c2 = Conversation(O["O07"], None)
check("next time the same short form is not asked again",
      "MED019" in skus(c2) and c2.target()["match"]["status"] == "matched")

# --- no, then a corrected name
forget()
c = Conversation(O["O07"], None)
c.buyer_says("nahi")
check("no to the suggestion: agent says it cannot find it, still waiting", c.open and "MED019" not in skus(c))
c.buyer_says("Electral")
check("a corrected name is matched again", "MED019" in skus(c))

# --- skip a line
forget()
c = Conversation(O["O07"], None)
c.buyer_says("chhodo")
check("skip leaves the line out", "MED019" not in skus(c) and
      all(l["key"] != "Electrol" for l in c.result["lines"]))

# --- choose between two medicines: by number, by name, and a bare yes is not enough
for answer, want in [("2", "Pantop 40"), ("pantop", "Pantop 40"), ("Pan 40", "Pan 40")]:
    forget()
    c = Conversation(O["O02"], None)
    c.buyer_says(answer)
    got = [l["match"]["brand"] for l in c.result["lines"] if l["key"] == "Pan 40"]
    check(f"O02 answer {answer!r} picks {want}", not c.open and got == [want])
forget()
c = Conversation(O["O02"], None)
n = len(c.turns)
c.buyer_says("haan")
check("a bare yes to a two-way question asks again", c.open and len(c.turns) == n + 2)

# --- Marathi
forget()
c = Conversation(O["O12"], None)
c.buyer_says("2")
check("Marathi order, choice by number", not c.open)
check("Marathi conversation replies in Marathi", all("Namaste" not in t for w, t, m in c.turns if w == "agent"))

# --- missing quantity
forget()
order = dict(order_id="T1", customer_id="C001", channel="text", language="Hinglish",
             raw="Dolo 650 ke 10 patte aur Cetzine ke patte bhejna")
c = Conversation(order, None)
check("missing quantity is asked", c.open and c.target()["qty_missing"])
n = len(c.turns)
c.buyer_says("kitna")
check("a reply without a number asks again", c.open and len(c.turns) == n + 2)
c.buyer_says("20")
check("quantity answered", not c.open and any(l["qty"] == 20 for l in c.result["lines"]))

# --- every message the agent sent passed the guard; a held order is not re-opened
forget()
c = Conversation(O["O07"], None)
c.buyer_says("haan")
finish(c)
check("guard passed on every agent message", all(m["guard"]["passed"] for w, t, m in c.turns
                                                 if w == "agent" and m.get("guard")))
c = Conversation(O["O04"], None)
check("a held order opens no question", c.result["decision"] == "hold" and not c.open)

print("\nAll conversation checks passed." if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
