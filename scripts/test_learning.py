"""Check that a confirmed short form is remembered, for that chemist only.

    python scripts/test_learning.py

Uses a temporary store, so it never touches your real learned_aliases.json.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["DESK_LEARNED_PATH"] = str(Path(tempfile.mkdtemp()) / "learned.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import data as D  # noqa: E402
from desk.agent import get_data, process  # noqa: E402

d = get_data()
o13 = next(o for o in d["orders"] if o["order_id"] == "O13")


def line(res, query):
    return next(l for l in res["lines"] if l["query"].lower() == query.lower())


# 1. First time: the agent does not know "Glyco GP", so it asks.
r1 = process(o13)
l1 = line(r1, "Glyco GP")
assert r1["decision"] == "ask" and l1["match"]["status"] == "ask", "should ask the first time"
top = l1["match"]["alternatives"][0]
print(f"1. First time: asks about 'Glyco GP'. Top guess {top['brand']} at {l1['match']['confidence']}.")

# 2. The owner confirms it means Glycomet GP 2. It is remembered for this chemist.
D.learn_alias("C005", "Glyco GP", "MED011")
print("2. Owner confirms: Glyco GP = Glycomet GP 2 (saved for chemist C005).")

# 3. Same chemist, same short form: no question this time.
r2 = process(o13)
l2 = line(r2, "Glyco GP")
assert l2["match"]["status"] == "matched" and l2["match"]["sku"] == "MED011", "should remember"
assert l2["match"]["via"] == "learned short form"
print(f"3. Next order: matched to {l2['match']['brand']} at confidence {l2['match']['confidence']} "
      f"(via {l2['match']['via']}). Decision: {r2['decision']}.")

# 4. A different chemist who writes the same short form is still asked.
other = dict(o13, order_id="O13b", customer_id="C001")
r3 = process(other)
assert line(r3, "Glyco GP")["match"]["status"] == "ask", "must not leak to other chemists"
print("4. Different chemist (C001) writing 'Glyco GP' is still asked. Learning is per chemist.")

# 5. Forgetting works.
D.forget_alias("C005", "Glyco GP")
assert line(process(o13), "Glyco GP")["match"]["status"] == "ask"
print("5. Forgotten: the agent asks again.")
print("\nAll learning checks passed.")
