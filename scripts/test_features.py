"""Substitutes and "same as last time": what the agent may offer, and what it must never do.

    python scripts/test_features.py
"""
import copy
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "desk.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "learned.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk.agent import get_data, process  # noqa: E402
from desk.data import TODAY  # noqa: E402
from desk.dialog import Conversation  # noqa: E402
from desk.rulebook import rulebook  # noqa: E402
from desk.rules import find_substitute  # noqa: E402
from desk.sie_io import policy_check  # noqa: E402

d = get_data()
O = {o["order_id"]: o for o in d["orders"]}
cat, stock, rules = d["catalogue"], d["stock"], d["rules"]
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def run(oid, answers):
    Path(os.environ["DESK_LEARNED_PATH"]).unlink(missing_ok=True)  # each run starts with nothing remembered
    c = Conversation(O[oid], None, log=False)
    for a in answers:
        if c.open:
            c.buyer_says(a)
    return c


# --- substitute rules
sub = find_substitute("MED020", 12, stock, cat, rules)
check("Digene (expiring) gets Gelusil as the offer", sub and sub["sku"] == "MED026")
check("a controlled H1 drug is never substituted", find_substitute("MED022", 5, stock, cat, rules) is None)
check("no offer when no other brand has the same salt and strength (Dolo 650)",
      find_substitute("MED001", 10, stock, cat, rules) is None)
near = copy.deepcopy(stock)
near["MED026"]["expiry"] = TODAY + timedelta(days=30)
check("the replacement must pass the shelf-life rule too", find_substitute("MED020", 12, near, cat, rules) is None)
gone = copy.deepcopy(stock)
gone["MED026"]["qty"] = 0
check("the replacement must be in stock", find_substitute("MED020", 12, gone, cat, rules) is None)
out = copy.deepcopy(stock)
out["MED003"]["qty"] = 0
pan = find_substitute("MED003", 10, out, cat, rules)
check("Pantop out of stock offers Pan 40 and flags the different pack", pan and pan["sku"] == "MED004" and pan["pack_differs"])
other_strength = copy.deepcopy(cat)
other_strength["MED026"]["strength"] = "different"
check("a different strength is never offered", find_substitute("MED020", 12, stock, other_strength, rules) is None)

# --- substitute conversation: offered, never silent
c = run("O07", ["haan"])
check("O07: the Gelusil offer is a question, order is not accepted yet",
      c.open and c.result["decision"] == "ask" and "Gelusil" in c.turns[-1][1])
check("O07: one question per message", c.turns[-1][1].count("Haan ya nahi") == 1)
check("O07: the held Digene line is not shipped while unanswered",
      all(l["match"]["brand"] != "Digene Gel 200ml" or l["allocation"]["status"] == "held_expiry" for l in c.result["lines"]))
c.buyer_says("haan")
r = c.result
check("accepted: Gelusil ships in place of Digene", not c.open and "Gelusil MPS 200ml: 12 patte (Digene Gel 200ml ki jagah)" in r["reply"])
check("accepted: the order still waits for the owner", r["requires_human_approval"])
check("accepted: the owner is told it is a substitution",
      any("Substitution needs the owner's approval" in x for x in r["reasons"]))
check("accepted: credit rules count the replacement, not the original",
      r["order_value"] == round(sum(cat[s]["ptr"] * q for s, q in
                                    [("MED017", 50), ("MED018", 10), ("MED019", 20), ("MED014", 15), ("MED026", 12)]), 2))
c = run("O07", ["haan", "nahi"])
check("declined: Digene stays held and the order is partly filled",
      not c.open and c.result["decision"] == "partial" and "Gelusil" not in c.result["reply"])
c = run("O07", ["haan", "shayad"])
check("an unclear answer to a substitute offer asks again", c.open and "haan ya nahi" in c.turns[-1][1].lower())

# --- same as last time
c = Conversation(O["O15"], None, log=False)
r = c.result
check("O15: asks before repeating the last order", c.open and r["decision"] == "ask" and r["reorder"]["answer"] is None)
check("O15: the reply lists the last order's lines",
      all(i["brand"] in r["reply"] for i in r["reorder"]["items"]))
check("O15: nothing is shipped or sent to the owner while unconfirmed", not r["requires_human_approval"])
c.buyer_says("nahi")
check("O15: no repeats the order, it asks what they want instead",
      not c.open and not any(l["from_history"] for l in c.result["lines"]) and "kaunsi dawai" in c.turns[-1][1])
c = run("O15", ["haan"])
check("O15: yes brings in the last order's lines", any(l["from_history"] for l in c.result["lines"]))
c = run("O15", ["haan", "haan"])
check("O15: repeat plus substitute ends waiting for the owner",
      not c.open and c.result["requires_human_approval"] and
      any("Repeated the order from" in x for x in c.result["reasons"]))
check("O15: the repeat order is checked against stock and expiry like any other",
      any(l["allocation"] and l["allocation"]["status"] == "held_expiry" for l in run("O15", ["haan"]).result["lines"]))
mr = dict(O["O15"], order_id="T2", customer_id="C002", language="Marathi", raw="मागच्या वेळेसारखा ऑर्डर पाठवा")
c = Conversation(mr, None, log=False)
check("Marathi 'same as last time' is understood and answered in Marathi",
      c.open and c.result["reorder"] and "मागच्या वेळी" in c.turns[-1][1])
plain = process(O["O01"], None)
check("an ordinary order never triggers a repeat", plain["reorder"] is None)

# --- safety: every message passes the guard and never reveals money
for oid, ans in [("O07", ["haan", "haan"]), ("O15", ["haan", "haan"])]:
    c = run(oid, ans)
    check(f"{oid}: every agent message passed the guard",
          all(m["guard"]["passed"] for w, t, m in c.turns if w == "agent" and m.get("guard")))

# --- the rulebook says what the code enforces
rb = rulebook(rules)
text = " ".join(r["rule"] for r in rb)
check("rulebook quotes the live thresholds", f"{rules['match']['auto_accept_confidence']:.2f}" in text
      and f"{rules['min_shelf_life_days']} days" in text and f"{rules['credit']['needs_approval_if_order_value_gt']:,}" in text)
check("every rule says who acts", all(r["who"] in ("agent alone", "buyer must confirm", "owner must approve", "never") for r in rb))
check("'confirmed' is blocked in a reply for any decision",
      all(policy_check("Aapka order confirm ho gaya", dec) for dec in ("accept", "partial", "needs_approval", "ask", "hold")))
check("credit figures are blocked in a reply", bool(policy_check("Aapki credit limit 150000 hai", "accept")))

print("\nAll feature checks passed." if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
