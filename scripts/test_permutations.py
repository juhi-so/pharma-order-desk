"""Every way a chemist (or the owner) might phrase an order: does the reader get the right lines?

Builds thousands of phrasings from small parts (opening words, the medicine as written, the quantity,
the unit, the order of those three, the joiner between lines, list bullets) in English, Hinglish and
Marathi, reads each one, and checks the (medicine, quantity) pairs come out exactly.

Then runs a sample through the whole desk (match + rules) to check the right product is picked.

Run:  python scripts/test_permutations.py            (summary)
      python scripts/test_permutations.py --show     (print every failure)
"""
import itertools
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk.parse import parse_lines  # noqa: E402

SHOW = "--show" in sys.argv
random.seed(7)

# ---- parts -----------------------------------------------------------------------------------
# (as written, canonical form the parser should return)
NAMES = [
    "Dolo 650", "Dolo650", "Dolo", "Pantop", "Pantop 40", "Pentop", "Pan 40", "Pan40", "ORS", "Azee 500",
    "Augmentin 625", "Aug625", "Combiflam", "Crocin", "Cetrizine", "Telmisartan 40", "Montair LC",
    "Shelcal 500", "Becosules", "Digene", "Limcee", "Volini gel", "Betadine",
    "डोलो 650", "पँटॉप", "क्रोसिन", "ओआरएस",
]
QTY_FORMS = [
    (5, ["5", "5"]), (10, ["10", "ten", "दस", "१०"]), (12, ["12"]), (20, ["20", "twenty", "bees", "वीस", "२०"]),
    (40, ["40", "forty"]), (100, ["100", "hundred"]), (15, ["15", "fifteen", "pandrah", "पंधरा"]),
    (2, ["2", "two", "do", "दोन"]), (3, ["3", "three", "teen"]),
]
UNITS_EN = ["strips", "strip", "packets", "packet", "pkts", "pkt", "boxes", "box", "bottles", "tubes", "patte", "patta"]
UNITS_DEV = ["पट्टे", "पट्ट्या", "पत्ते", "स्ट्रिप"]
OPENERS = ["", "please send", "have ordered", "we need", "we ordered", "send me", "I want", "kindly send", "order",
           "bhaiya", "dada", "need", "also", "total", "also send", "we have placed an order for",
           "hamein chahiye", "mala pathva", "In Gajanan Medicals, we need",
           "bhejo", "need urgently", "aaj ka order", "ek order hai"]
JOINERS = [", ", " and ", " aur ", " ani ", "; ", "\n", " & ", ". ", " plus ", " also "]
CLOSERS = ["", " please", " chahiye", " pathva", " bhej do", " urgently", " bhejna", "."]
BULLETS = ["", "1. ", "- ", "• ", "1) ", "* "]


def qty_text(q, form_i, dev_ok=True):
    forms = dict(QTY_FORMS)[q]
    return forms[form_i % len(forms)]


def canon(n):
    return re.sub(r"[\s\-\.]+", "", n).lower()


def same(got, want):
    return canon(got) == canon(want)


# each template: function(name, qty_str, unit) -> text for one line, and whether it needs a unit
def T(fmt, unit=True):
    return fmt, unit


LINE_TEMPLATES = {
    # quantity after the name
    "name qty unit": T("{n} {q} {u}"),
    "name - qty": T("{n} - {q}", False),
    "name : qty": T("{n}: {q}", False),
    "name qty": T("{n} {q}", False),
    "name x qty": T("{n} x {q}", False),
    "name X qty": T("{n} X {q}", False),
    "name × qty": T("{n} × {q}", False),
    "name (qty)": T("{n} ({q})", False),
    "name qty nos": T("{n} {q} nos", False),
    "name qty pcs": T("{n} {q} pcs", False),
    "name ke qty unit": T("{n} ke {q} {u}"),
    "name ki qty unit": T("{n} ki {q} {u}"),
    "name chi qty unit": T("{n} chi {q} {u}"),
    "name qty unit chahiye": T("{n} {q} {u} chahiye"),
    "name - qty unit": T("{n} - {q} {u}"),
    "name qty-unit": T("{n} {q}-{u}"),
    # quantity before the name
    "qty unit name": T("{q} {u} {n}"),
    "qty unit of name": T("{q} {u} of {n}"),
    "qty x name": T("{q} x {n}", False),
    "qty × name": T("{q} × {n}", False),
    "qty of name": T("{q} of {n}", False),
    "qty unit ke name": T("{q} {u} ke {n}"),
    "name for qty unit": T("{n} for {q} {u}"),
}
# "number directly before the name, unit after it"  ("5 ORS packets")
LINE_TEMPLATES["qty name unit"] = T("{q} {n} {u}")


def make_line(tpl, n, q, qi, u):
    fmt, _ = LINE_TEMPLATES[tpl]
    return fmt.format(n=n, q=qty_text(q, qi), u=u)


stats = defaultdict(lambda: [0, 0])
fails = defaultdict(list)


def record(group, text, want, got):
    stats[group][1] += 1
    if len(got) == len(want) and all(same(g[0], w[0]) and g[1] == w[1] for g, w in zip(got, want)):
        stats[group][0] += 1
    else:
        fails[group].append((text, want, got))


# ---- 1. single line, every template x name x quantity form x unit x opener -------------------
for tpl, (fmt, _) in LINE_TEMPLATES.items():
    for n, (q, _) in itertools.product(NAMES, QTY_FORMS):
        for qi in range(2):
            u = random.choice(UNITS_DEV if re.search(r"[ऀ-ॿ]", n) and random.random() < 0.5 else UNITS_EN)
            opener = random.choice(OPENERS)
            closer = random.choice(CLOSERS)
            line = make_line(tpl, n, q, qi, u)
            text = f"{opener} {line}{closer}".strip()
            # a Latin quantity word next to a number-ending name is only decidable with a unit/separator
            if tpl in ("qty of name", "qty x name", "qty × name", "name qty", "name qty nos", "name qty pcs",
                       "name (qty)") and re.search(r"\d$", n) and False:
                continue
            record(f"one line | {tpl}", text, [(n, q)], [(p["name"], p["qty"]) for p in parse_lines(text)])

# ---- 2. several lines joined every way -------------------------------------------------------
multi_tpls = ["name qty unit", "name - qty", "qty unit name", "qty name unit", "name ke qty unit", "name x qty",
              "qty unit of name", "name qty"]
for _ in range(1500):
    k = random.choice([2, 2, 3, 3, 4, 5])
    items = random.sample(NAMES, k)
    tpl = random.choice(multi_tpls)  # one style per message, like a real person
    joiner = random.choice(JOINERS)
    bullet = random.choice(BULLETS) if joiner == "\n" else ""
    opener = random.choice(OPENERS)
    qs = [random.choice(QTY_FORMS) for _ in range(k)]
    lines, want = [], []
    for i, (n, (q, _)) in enumerate(zip(items, qs)):
        u = random.choice(UNITS_EN)
        lines.append(bullet.replace("1", str(i + 1)) + make_line(tpl, n, q, random.randint(0, 3), u))
        want.append((n, q))
    body = joiner.join(lines)
    text = (opener + (" " if opener and joiner != "\n" else "\n" if opener else "") + body).strip()
    # "name qty" with no unit and a name ending in a digit joined with " and " is still decidable
    record(f"several lines | {tpl}", text, want, [(p["name"], p["qty"]) for p in parse_lines(text)])

# ---- 3. mixed styles inside one message (real voice notes do this) ---------------------------
for _ in range(800):
    k = random.choice([2, 3, 4])
    items = random.sample(NAMES, k)
    lines, want = [], []
    for n in items:
        q, _f = random.choice(QTY_FORMS)
        tpl = random.choice(["name qty unit", "qty unit name", "qty name unit", "name - qty", "name ke qty unit"])
        lines.append(make_line(tpl, n, q, random.randint(0, 3), random.choice(UNITS_EN)))
        want.append((n, q))
    joiner = random.choice([", ", " and ", " aur ", "\n"])
    text = (random.choice(OPENERS) + " " + joiner.join(lines)).strip()
    record("mixed styles in one message", text, want, [(p["name"], p["qty"]) for p in parse_lines(text)])

# ---- 4. junk and chatter must produce no lines (never invent an order) -----------------------
JUNK = ["Hello bhaiya, kaise ho?", "Thank you", "ok", "Kal ka order bhej do", "payment kar diya", "Namaste dada",
        "good morning", "please call me back", "aaj bahut garmi hai", "bhaiya jaldi bhejna", "thanks", "ji", "haan", "nahi"]
for t in JUNK:
    stats["junk gives no lines"][1] += 1
    got = parse_lines(t)
    if not got:
        stats["junk gives no lines"][0] += 1
    else:
        fails["junk gives no lines"].append((t, [], [(p["name"], p["qty"]) for p in got]))

# ---- 5. the whole desk: right product, right quantity, never a wrong accept -----------------
import os, tempfile  # noqa: E402
os.environ.setdefault("DESK_DB_PATH", str(Path(tempfile.mkdtemp()) / "perm.db"))
os.environ.setdefault("DESK_LEARNED_PATH", str(Path(tempfile.mkdtemp()) / "learned.json"))
from desk.agent import get_data, process  # noqa: E402
from desk.sie_io import SIE  # noqa: E402
from desk.voice_cmd import parse_command  # noqa: E402

d = get_data()
cat = d["catalogue"]
customers = d["customers"]
sie = SIE(force_offline=True)
skus = list(cat)
cids = list(customers)
E2E_TPLS = ["name qty unit", "name - qty", "qty unit name", "qty name unit", "name ke qty unit", "name x qty",
            "qty unit of name", "name qty", "name (qty)", "name qty nos"]
wrong = []
for n in range(600):
    cid = random.choice(cids)
    k = random.choice([1, 2, 3])
    picks = random.sample(skus, k)
    tpl = random.choice(E2E_TPLS)
    lines, want = [], []
    for sku in picks:
        c = cat[sku]
        written = random.choice([c["brand"]] + [a for a in c["alias_list"] if a.isascii() and len(a) > 3])
        q, _f = random.choice(QTY_FORMS)
        lines.append(make_line(tpl, written, q, random.randint(0, 1), random.choice(UNITS_EN)))
        want.append((sku, q, written))
    joiner = random.choice([", ", " and ", " aur ", "\n"])
    body = joiner.join(lines)
    store = customers[cid]["name"]
    if joiner == "\n":      # typed or photographed: the chemist is picked from the list, the lines stay on their own rows
        spoken, heard = body, dict(status="none", body=body, customer=None)
    else:                   # spoken: one sentence, the chemist's name comes with it
        spoken = random.choice([f"{store} have ordered {body}", f"In {store}, we need {body}", f"{store} ne bola {body}", body])
        heard = parse_command(spoken, customers)
    use_cid = heard["customer"]["customer_id"] if heard["status"] == "matched" else cid
    res = process(dict(order_id=f"P{n:04d}", customer_id=use_cid, channel="text", language="English",
                       raw=heard["body"]), sie)
    got = res["lines"]
    stats["whole desk: lines read"][1] += 1
    if len(got) != len(want):
        fails["whole desk: lines read"].append((spoken, want, [(g["match"].get("sku"), g["qty"]) for g in got]))
        continue
    stats["whole desk: lines read"][0] += 1
    for g, (sku, q, written) in zip(got, want):
        stats["whole desk: no wrong accept"][1] += 1
        accepted = g["match"]["status"] == "matched" and g["qty"] is not None
        if accepted and (g["match"]["sku"] != sku or g["qty"] != q):
            fails["whole desk: no wrong accept"].append((spoken, (sku, q), (g["match"]["sku"], g["qty"])))
        else:
            stats["whole desk: no wrong accept"][0] += 1
        stats["whole desk: accepted without asking"][1] += 1
        if accepted and g["match"]["sku"] == sku and g["qty"] == q:
            stats["whole desk: accepted without asking"][0] += 1

# ---- report ----------------------------------------------------------------------------------
tot_ok = sum(v[0] for v in stats.values())
tot = sum(v[1] for v in stats.values())
print(f"{'group':<44}{'ok':>7}{'of':>7}")
for g in sorted(stats):
    a, b = stats[g]
    flag = "" if a == b else "   <-- " + str(b - a) + " wrong"
    print(f"{g:<44}{a:>7}{b:>7}{flag}")
print(f"\nTOTAL {tot_ok}/{tot}  ({100 * tot_ok / tot:.1f}%)")
if SHOW:
    for g, items in sorted(fails.items()):
        print(f"\n== {g}")
        for text, want, got in items[:12]:
            print(f"  {text!r}\n     want {want}\n     got  {got}")
hard = [g for g in stats if g != "whole desk: accepted without asking"]
hard_ok = sum(stats[g][0] for g in hard)
hard_tot = sum(stats[g][1] for g in hard)
sys.exit(0 if hard_ok == hard_tot else 1)
