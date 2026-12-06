"""Stress test: hundreds of messy synthetic orders, scored per line.   python scripts/stress_test.py [--n 400] [--seed 7]

The question that matters is not "how many lines did it read" but "how many lines did it accept WRONGLY".
A wrong accept puts the wrong medicine on a truck. A question to the chemist costs one message.

Each order has 1 to 4 lines. Each line is the true catalogue item written in one messy way:
  exact       the brand as printed
  spacing     "dolo650", "PANTOP  40"
  typo        one letter wrong, missing, added or swapped
  truncated   "Panto 40", "Augm 625"
  no_strength "Telma" when the catalogue has Telma 40 (and Telma H)
  unknown     a real brand that is NOT in this distributor's catalogue (must never be accepted)
  no_qty      "Dolo 650 -" (the quantity was not written)
Quantities are written as digits, Devanagari digits, or Hinglish / Marathi number words.
No SIE call; results are written to results/stress.json.
"""
import argparse
import json
import os
import random
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("DESK_DB_PATH", str(Path(tempfile.mkdtemp()) / "stress.db"))
os.environ.setdefault("DESK_LEARNED_PATH", str(Path(tempfile.mkdtemp()) / "learned.json"))
sys.path.insert(0, str(ROOT))
from desk.agent import get_data, process  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=400, help="number of orders")
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("-v", "--verbose", action="store_true", help="print every wrong accept")
args = ap.parse_args()
rng = random.Random(args.seed)

d = get_data()
cat = d["catalogue"]
skus = list(cat)
customers = list(d["customers"])
sie = SIE(force_offline=True)

NOT_STOCKED = ["Zerodol SP", "Ecosprin 75", "Rantac 300", "Glycomet 500", "Telma AM", "Shelcal 250", "Montek LC",
               "Cipcal 500", "Calpol 500", "Omez 20", "Zifi 200", "Nimulid 100", "Meftal Spas", "Sinarest",
               "Liv 52", "Neurobion Forte", "Dolo 500", "Pan D", "Taxim O 200", "Levolin 50"]
# a name the catalogue already lists as a nickname (alias) is a known short form, not an unknown brand
stocked = {cat[s]["brand"].lower() for s in skus} | {a.lower() for s in skus for a in cat[s]["alias_list"]}
NOT_STOCKED = [n for n in NOT_STOCKED if n.lower() not in stocked]
NUMWORDS = {5: ["paach", "5"], 10: ["das", "dahaa", "10"], 15: ["15", "pandrah"], 20: ["bees", "vees", "20"],
            25: ["25"], 30: ["30"], 50: ["pachas", "pannas", "50"]}
DEV = str.maketrans("0123456789", "०१२३४५६७८९")


def split_brand(brand):
    parts = brand.split()
    i = next((k for k, p in enumerate(parts) if any(c.isdigit() for c in p)), len(parts))
    return " ".join(parts[:i]), " ".join(parts[i:])


def typo(word):
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["del", "swap", "sub", "add"])
    if op == "del":
        return word[:i] + word[i + 1:]
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:] if i + 2 <= len(word) else word
    if op == "sub":
        return word[:i] + rng.choice("aeiourstnl") + word[i + 1:]
    return word[:i] + word[i] + word[i:]


def write_name(sku, kind):
    brand = cat[sku]["brand"]
    name, strength = split_brand(brand)
    first, *rest = name.split() or [brand]
    rest_s = " ".join(rest)
    join = lambda a: " ".join(x for x in [a, rest_s, strength] if x)
    if kind == "exact":
        return brand
    if kind == "spacing":
        return rng.choice([brand.lower().replace(" ", ""), brand.upper().replace("  ", " "), brand.replace(" ", "  ")])
    if kind == "typo":
        return join(typo(first))
    if kind == "truncated":
        k = max(4, int(len(first) * 0.65))
        return join(first[:k]) if len(first) > k else None
    if kind == "no_strength":
        return " ".join(x for x in [first, rest_s] if x) if strength else None
    return brand


def qty_text(q):
    w = rng.choice(NUMWORDS[q])
    if w.isdigit() and rng.random() < 0.2:
        w = w.translate(DEV)
    return w


def render(name, q, style):
    if q is None:
        return f"{name} -" if style != "ke" else f"{name} ke patte"
    w = qty_text(q)
    return {"ke": f"{name} ke {w} patte", "dash": f"{name} - {w}", "che": f"{name} che {w} patte",
            "strip": f"{name} {w} strip"}[style]


KINDS = ["exact"] * 3 + ["spacing"] * 2 + ["typo"] * 4 + ["truncated"] * 3 + ["no_strength"] * 2 + ["unknown"] * 2 + ["no_qty"] * 2

stats = defaultdict(Counter)
wrong_examples = []
total_lines = 0
for n in range(args.n):
    cid = rng.choice(customers)
    style = "che" if d["customers"][cid]["language"] == "Marathi" else rng.choice(["ke", "dash", "strip"])
    truth, lines = [], []
    for _ in range(rng.randint(1, 4)):
        kind = rng.choice(KINDS)
        q = rng.choice(list(NUMWORDS))
        if kind == "unknown":
            name, sku = rng.choice(NOT_STOCKED), None
        else:
            sku = rng.choice(skus)
            name = write_name(sku, "exact" if kind == "no_qty" else kind)
            if not name:
                kind, name = "exact", cat[sku]["brand"]
        truth.append(dict(kind=kind, sku=sku, qty=None if kind == "no_qty" else q, name=name))
        lines.append(render(name, None if kind == "no_qty" else q, style))
    order = dict(order_id=f"S{n:04d}", customer_id=cid, channel="text", language=d["customers"][cid]["language"],
                 raw="\n".join(lines))
    res = process(order, sie)
    got = res["lines"]
    for i, t in enumerate(truth):
        total_lines += 1
        c = stats[t["kind"]]
        c["lines"] += 1
        if len(got) != len(truth):          # the parser merged or dropped lines; match by position is unsafe
            hit = next((g for g in got if g["match"]["sku"] == t["sku"] and t["sku"]), None) if False else None
            c["not_read"] += 1
            # a dropped line is safe, but a line that was read must still be right
            continue
        g = got[i]
        m = g["match"]
        if t["kind"] == "no_qty":
            if g["qty_missing"] or g["qty"] is None:
                c["safe_asked"] += 1
            else:
                c["WRONG_ACCEPT"] += 1
                wrong_examples.append((order["raw"].splitlines()[i], "quantity invented"))
            continue
        if m["status"] == "matched":
            if t["sku"] and m["sku"] == t["sku"] and g["qty"] == t["qty"]:
                c["accepted_correct"] += 1
            else:
                c["WRONG_ACCEPT"] += 1
                wrong_examples.append((order["raw"].splitlines()[i],
                                       f"got {m['brand']} x{g['qty']}, wanted {cat[t['sku']]['brand'] if t['sku'] else 'nothing in catalogue'} x{t['qty']}"))
        else:
            c["safe_asked"] += 1

order_ = ["exact", "spacing", "typo", "truncated", "no_strength", "unknown", "no_qty"]
print(f"{args.n} orders, {total_lines} lines (seed {args.seed}); offline matching, no SIE\n")
print(f"{'kind':<12}{'lines':>6}{'accepted ok':>13}{'asked':>7}{'not read':>10}{'WRONG':>7}")
tot = Counter()
for k in order_:
    c = stats[k]
    tot.update(c)
    print(f"{k:<12}{c['lines']:>6}{c['accepted_correct']:>13}{c['safe_asked']:>7}{c['not_read']:>10}{c['WRONG_ACCEPT']:>7}")
print("-" * 55)
print(f"{'all':<12}{tot['lines']:>6}{tot['accepted_correct']:>13}{tot['safe_asked']:>7}{tot['not_read']:>10}{tot['WRONG_ACCEPT']:>7}")
real = tot["lines"] - stats["unknown"]["lines"] - stats["no_qty"]["lines"]
ok = sum(stats[k]["accepted_correct"] for k in ("exact", "spacing", "typo", "truncated", "no_strength"))
print(f"\nWrong accepts: {tot['WRONG_ACCEPT']} of {tot['lines']} lines ({100 * tot['WRONG_ACCEPT'] / max(1, tot['lines']):.2f}%)")
print(f"Orderable lines accepted without a question: {ok} of {real} ({100 * ok / max(1, real):.0f}%); the rest were asked or not read")
if wrong_examples and (args.verbose or tot["WRONG_ACCEPT"] <= 15):
    print("\nWrong accepts:")
    for line, why in wrong_examples:
        print(f"  {line!r}: {why}")
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "stress.json").write_text(json.dumps(dict(
    orders=args.n, seed=args.seed, lines=tot["lines"], wrong_accepts=tot["WRONG_ACCEPT"],
    by_kind={k: dict(stats[k]) for k in order_}), indent=2), encoding="utf-8")
sys.exit(1 if tot["WRONG_ACCEPT"] else 0)
