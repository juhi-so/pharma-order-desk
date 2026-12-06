"""Voice commands: the agent works out which chemist an order is from.   python scripts/test_voice.py

Uses typed transcripts, so it runs without a microphone or an SIE key.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ["DESK_DB_PATH"] = str(tmp / "t.db")
os.environ["DESK_LEARNED_PATH"] = str(tmp / "l.json")

from desk.agent import get_data  # noqa: E402
from desk.dialog import Conversation  # noqa: E402
from desk.sie_io import SIE  # noqa: E402
from desk.voice_cmd import build_order, listen, parse_command  # noqa: E402

C = get_data()["customers"]
ok = bad = 0


def check(label, cond, extra=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + label + (f"   {extra}" if extra and not cond else ""))


# 1. the chemist is found, whichever way the sentence is built
cases = [
    ("Apna Chemist ka order hai. Dolo 650 ke bees patte", "C007", "Dolo 650 ke bees patte"),
    ("Yeh order Gajanan Medicals se aaya hai, Dolo 650 20 patte", "C002", "Dolo 650 20 patte"),
    ("Dolo 650 ke bees patte, ye order Vardhaman ka hai", "C005", "Dolo 650 ke bees patte"),
    ("हा ऑर्डर गजानन मेडिकल्स कडून आला आहे. डोलो ६५० चे वीस पट्टे", "C002", "डोलो ६५० चे वीस पट्टे"),
    ("Om chemist ka order hai Augmentin 625 30", "C003", "Augmentin 625 30"),
    ("Lifeline Pharma ka order Pan 40 10 strip", "C008", "Pan 40 10 strip"),
]
for text, cid, body in cases:
    r = parse_command(text, C)
    check(f"finds {cid} in: {text[:40]}", r["status"] == "matched" and r["customer"]["customer_id"] == cid, r)
    check("   leaves only the order", r["body"] == body, repr(r["body"]))

# 2. unsure or missing -> asks / says none, never guesses
r = parse_command("Dolo 650 ke bees patte bhejna", C)
check("no chemist named -> none", r["status"] == "none" and r["customer"] is None)
r = parse_command("Medical ka order hai Dolo 650 20 patte", C)
check("only a generic word ('Medical') -> none, not a guess", r["status"] == "none", r)
r = parse_command("Gajanam medikals se order, Pan 40 10", C)
check("misheard name -> asks with options", r["status"] in ("ask", "matched") and r["alternatives"], r)
r = parse_command("", C)
check("silence -> nothing heard", r["status"] == "none" and r["customer"] is None)

# 3. spoken commands never approve money
r = parse_command("approve kar do", C)
check("'approve' by voice is refused", r["status"] == "refused")
r = parse_command("Apna Chemist ka order Dolo 650 approve 20 patte", C)
check("an order that happens to say 'approve' is still an order", r["status"] == "matched")

# 4. end to end: voice command -> conversation -> same rules as any order
sie = SIE(force_offline=True)
v = listen(sie, typed="Apna Chemist ka order hai. Combiflam 50 aur Electrol 20", customers=C)
check("listen() accepts a typed transcript", v["status"] == "matched" and v["source"] == "typed transcript")
order = build_order(C, v["customer"]["customer_id"], v["body"])
conv = Conversation(order, sie, pre_read=(v["body"], "voice command (typed transcript)"))
check("order is read from the command text", "Combiflam" in conv.result["input_text"])
check("order belongs to the chemist named in the command", conv.result["customer_id"] == "C007")
check("unsure name still becomes a question", conv.open and conv.result["decision"] == "ask", conv.result["decision"])
conv.buyer_says("haan")
check("then the normal flow continues", conv.result["lines"][1]["match"]["brand"] == "ORS Electral")

# 5. rules still apply: a held chemist is held, spoken or typed
v = listen(sie, typed="Janseva Pharmacy kadun order, Alprax 0.25 10", customers=C)
conv = Conversation(build_order(C, v["customer"]["customer_id"], v["body"]), sie,
                    pre_read=(v["body"], "voice command (typed transcript)"))
check("expired licence + H1 -> hold, even by voice", conv.result["decision"] == "hold", conv.result["decision"])

# 6. offline without typed text says so plainly
v = listen(sie, audio_path=tmp / "none.wav", customers=C)
check("offline and no text -> asks to type, does not invent", v["status"] == "none" and "SIE" in v["note"], v)

# ---- English, as a speech model writes it
from desk.parse import parse_lines  # noqa: E402
v = listen(sie, typed="In Gajanan Medicals, we need ORS 10 packets and Pentop 15 packets.", customers=C)
check("English: store found and lead-in (\"In Gajanan Medicals, we need\") removed", v["status"] == "matched" and v["customer"]["customer_id"] == "C002"
      and v["body"].lower().startswith("ors") and "gajanan" not in v["body"].lower(), v["body"])
got = [(p["name"], p["qty"]) for p in parse_lines(v["body"])]
check("English: 'we need ORS 10 packets and Pentop 15 packets' gives two clean lines", got == [("ORS", 10), ("Pentop", 15)], got)
got = [(p["name"], p["qty"]) for p in parse_lines("Please send twenty strips of Dolo 650 and 10 packets of Pantop 40")]
check("English: quantity before the name, number words", got == [("Dolo 650", 20), ("Pantop 40", 10)], got)

# ---- spoken English with the number first and the unit last ("have ordered 5 ORS packets and 40 Pantop strips")
for text, want in [
    ("have ordered 5 ORS packets and 40 Pantop strips", [("ORS", 5), ("Pantop", 40)]),
    ("5 ORS packets and 40 Pantop strips", [("ORS", 5), ("Pantop", 40)]),
    ("we ordered 5 ORS packets, 40 Pantop strips", [("ORS", 5), ("Pantop", 40)]),
    ("40 Pantop strips and 5 ORS packets", [("Pantop", 40), ("ORS", 5)]),
    ("Dolo 650 ke 20 patte aur Pan 40 ke 10 strip", [("Dolo 650", 20), ("Pan 40", 10)]),
]:
    got = [(p["name"], p["qty"]) for p in parse_lines(text)]
    check(f"English number-first: '{text}'", got == want, got)

# ---- photo tables ("Augmentin | 625 - 25"): the strength stays in the name, the last number is the quantity
tbl = "<table><tr><td>Telma</td><td>40 - 40 strip</td></tr><tr><td>Augmentin</td><td>625 - 25 \"</td></tr><tr><td>Pantop</td><td>40 - 50 \"</td></tr></table>"
got = [(p["name"], p["qty"]) for p in parse_lines(tbl)]
check("photo table: strength stays in the name", got == [("Telma 40", 40), ("Augmentin 625", 25), ("Pantop 40", 50)], got)

# ---- Hindi words mixed in, and the speech model writing "strips" as "tips"
got = [(p["name"], p["qty"]) for p in parse_lines("में, ORS की 40 packet, Pantop 40 ke 40 tips जहिए")]
check("Hindi/English mix with 'tips' for strips", got == [("ORS", 40), ("Pantop 40", 40)], got)
got = [(p["name"], p["qty"]) for p in parse_lines("Pantop 40 ke 40 tipz")]
check("an unreadable unit keeps the line and asks (qty None), never drops it", got and got[0][1] is None, got)

# ---- Store, Medical, Medicals, Pharmacy ... are the same thing in a shop's name; the bare name works too
from desk.voice_cmd import parse_command as _pc  # noqa: E402
for said, cid in [("Gajanan Store have ordered 5 ORS packets", "C002"), ("Gajanan Medical ordered 5 ORS packets", "C002"),
                  ("Gajanan Medicals ordered 5 ORS packets", "C002"), ("Gajanan ordered 5 ORS packets", "C002"),
                  ("Gajanan Pharmacy 5 ORS packets", "C002"), ("गजानन स्टोअर्स ने ऑर्डर दिला", "C002"),
                  ("Samarth Store 5 ORS packets", "C006"), ("Samarth 5 ORS packets", "C006"),
                  ("Janseva Medical 5 ORS packets", "C004"), ("Vardhaman Pharmacy 5 ORS packets", "C005"),
                  ("Om Medical 5 ORS packets", "C003"), ("Om Store 5 ORS packets", "C003")]:
    h = _pc(said, C)
    check(f"store heard: '{said}'", h["status"] == "matched" and h["customer"]["customer_id"] == cid, h["status"])
h = _pc("Store 5 ORS packets", C)
check("a generic word alone is no chemist", h["status"] == "none", h["status"])
h = _pc("Om ordered 5 ORS packets", C)
check("a very short bare name only asks, never auto-matches", h["status"] == "ask", h["status"])

# ---- the speech model repeating itself is caught and collapsed
from desk.sie_io import looping, collapse_repeats  # noqa: E402
loop = "Dada Dolo 64, " + ", ".join(["Pantop 40"] * 40)
check("repeating transcript is detected", looping(loop) and not looping("Dolo 650 ke bees patte aur Pantop 40 ke das patte bhejna"))
check("repeats collapse to one copy", collapse_repeats(loop) == "Dada Dolo 64, Pantop 40", collapse_repeats(loop))

# ---- common short forms and spellings are in the catalogue
from desk.match import match as _match  # noqa: E402
from desk.agent import get_data as _gd  # noqa: E402
_cat = _gd()["catalogue"]
for q, sku in [("Pentop", "MED003"), ("Panto 40", "MED003"), ("ORS", "MED019"), ("Azee 500", "MED006"), ("Aug625", "MED005"),
               ("Telmisartan", "MED013"), ("Combi flam", "MED017"), ("Cetrizine", "MED007"), ("Ranitidine", "MED016")]:
    m = _match(q, _cat, _gd()["rules"]["match"])
    check(f"short form '{q}' -> {sku}", m["status"] == "matched" and m["sku"] == sku, m)

# ---- handwritten short forms: the right product comes first as a suggestion, never as an automatic match
for q, sku in [("Amy 625", "MED005"), ("Any 625", "MED005"), ("Azu", "MED006"), ("Celien", "MED007")]:
    m = _match(q, _cat, _gd()["rules"]["match"])
    check(f"handwriting '{q}' -> suggests {sku}, asks", m["status"] == "ask" and m["alternatives"][0]["sku"] == sku, m)

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
