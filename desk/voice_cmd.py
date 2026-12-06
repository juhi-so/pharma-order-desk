"""Voice commands: the staff member speaks, the agent works out which chemist the order is from.

    "Apna Chemist ka order hai. Dolo 650 ke bees patte aur Pantop 40 ke das patte."
    "हा ऑर्डर गजानन मेडिकल्स कडून आला आहे. डोलो ६५० चे वीस पट्टे."

parse_command() finds the chemist's name in the transcript, says how sure it is, and returns the rest
of the sentence as the order text. It follows the same rule as the medicine matcher: sure enough ->
use it, unsure -> ask, nothing close -> say so. It never picks a chemist it is not sure of.

Spoken commands never move money. "Approve" is refused: approving is a button the owner presses.
A spoken payment is only a proposal: the screen shows it and the owner confirms it with a button.
"""
import re
from difflib import SequenceMatcher

from .match import norm, skeleton
from .parse import UNITS, normalise_text

ACCEPT = 0.85       # same as the medicine matcher
ASK_ABOVE = 0.50    # below this the name was not heard at all
GAP = 0.10          # top two chemists closer than this -> ask

GENERIC = {"medical", "medicals", "stores", "store", "pharma", "pharmacy", "chemist", "druggist", "agency",
           "and", "medico", "drug", "house", "distributors"}

# words people say around the name ("ye order ... ka hai", "... kadun aala aahe")
CUES = {"in", "at", "for", "yeh", "ye", "ya", "yah", "this", "is", "order", "orders", "ka", "ki", "ke", "se", "aaya", "aya", "aaye",
        "hai", "hain", "from", "ne", "kadun", "kadoon", "aala", "ala", "ahe", "aahe", "ha", "he", "hya", "cha",
        "chaa", "chi", "che", "kaa", "liye", "mera", "meri", "customer", "party", "chemist",
        "bola", "bole", "bolo", "boli", "kaha", "kaho", "said", "says", "told", "sangitla", "sangitle", "mhanale",
        "mhanto", "boleche", "has", "have", "ordered", "placed", "we", "need",
        "यह", "ये", "हा", "हे", "हा", "ऑर्डर", "आर्डर", "का", "की", "के", "से", "आया", "आला", "आहे", "है", "हैं",
        "कडून", "चा", "ची", "चे", "कडे", "लिये", "साठी"}

APPROVE = re.compile(r"\b(approve|approved|manzoor|manjur|confirm kar|ok kar do)\b|मंजूर|मंजुर", re.I)


def _tokens(text):
    return re.findall(r"\S+", text)


_PUNCT = ",.;:।!?-\"'()[]“”‘’"


def _clean(tok):
    # strip punctuation only; Devanagari vowel signs (the "ा" in "हा") are not punctuation
    return tok.strip(_PUNCT)


def _forms(name):
    """The ways a chemist's name can be said: the full name, or the front of it ("Om Chemist", "Gajanan").
    A form that is a single short word ("Om") is never used on its own, it would match too much."""
    toks = [t for t in re.sub(r"\s+", " ", norm(name).replace("&", " ")).strip().split()]
    first_distinct = next((i for i, t in enumerate(toks) if t not in GENERIC), 0)
    forms = []
    for k in range(len(toks), first_distinct, -1):
        f = " ".join(toks[:k])
        if len(toks[:k]) > 1 or len(f) >= 4:
            forms.append(f)
    return forms or [" ".join(toks)]


def _score(heard, form):
    a, b = norm(heard), form
    if not a or not b:
        return 0.0
    r = SequenceMatcher(None, a, b).ratio()
    sa, sb = skeleton(a), skeleton(b)
    k = SequenceMatcher(None, sa, sb).ratio() * 0.95 if min(len(sa), len(sb)) >= 5 else 0.0
    return max(r, k) ** 2


def _is_quantity_word(tok):
    t = _clean(tok)
    if not t:
        return False
    if re.fullmatch(r"\d+", normalise_text(t).strip()):
        return True
    return bool(re.fullmatch(UNITS, t, re.I))


def _best_span(tokens, norm_tokens, forms):
    """Best (score, start, end) for any form over windows of the transcript."""
    best = (0.0, 0, 0)
    n = len(tokens)
    for form in forms:
        size = len(form.split())
        for w in range(max(1, size - 1), size + 2):
            for i in range(0, n - w + 1):
                heard = " ".join(norm_tokens[i:i + w]).strip()
                if not heard or re.search(r"\d", heard):
                    continue
                # a quantity word or a unit is never part of a chemist's name ("three" is not "Shree")
                if any(_is_quantity_word(t) for t in tokens[i:i + w]):
                    continue
                s = _score(heard, form)
                # a window that is just a filler word never counts
                if all(t in CUES for t in tokens[i:i + w]):
                    continue
                if s > best[0] or (s == best[0] and s > 0 and w > best[2] - best[1]):
                    best = (s, i, i + w)
    return best


def _strip_cues(tokens, start, end):
    """Drop the name and the little words next to it; return the rest of the transcript."""
    lo, hi = start, end
    gone = CUES | GENERIC | {"&"}
    for _ in range(4):
        if lo > 0 and _clean(tokens[lo - 1]).lower() in gone:
            lo -= 1
    for _ in range(6):
        if hi < len(tokens) and _clean(tokens[hi]).lower() in gone:
            hi += 1
    rest = tokens[:lo] + tokens[hi:]
    text = " ".join(rest).strip()
    return re.sub(r"^[\s,.;:।!?-]+|[\s,.;:।!?-]+$", "", text)


def parse_command(text, customers):
    """Return dict(status, customer, alternatives, body, transcript, note).

    status: matched | ask | none | refused
    customer: {customer_id, name, confidence} when matched
    alternatives: the closest chemists (for the 'which one?' question)
    body: the order text with the "this order is from ..." part taken out
    """
    text = (text or "").strip()
    out = dict(status="none", customer=None, alternatives=[], body=text, transcript=text, note="")
    if not text:
        out["note"] = "Nothing was heard."
        return out
    if APPROVE.search(text) and not re.search(r"\d", text):
        out.update(status="refused", note="Approving an order is done with the Approve button, not by voice.")
        return out

    tokens = _tokens(text)
    norm_tokens = [norm(_clean(t)) for t in tokens]
    scored = []
    for cid, c in customers.items():
        s, i, j = _best_span(tokens, norm_tokens, _forms(c["name"]))
        scored.append((s, cid, i, j))
    scored.sort(key=lambda x: -x[0])
    top = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    alts = [dict(customer_id=cid, name=customers[cid]["name"], confidence=round(s, 2))
            for s, cid, _, _ in scored[:3] if s >= ASK_ABOVE]
    out["alternatives"] = alts

    if top[0] >= ACCEPT and top[0] - second >= GAP:
        s, cid, i, j = top
        out.update(status="matched", body=_strip_cues(tokens, i, j),
                   customer=dict(customer_id=cid, name=customers[cid]["name"], confidence=round(s, 2)))
        out["note"] = f"Heard the chemist as {customers[cid]['name']} ({s:.2f})."
    elif top[0] >= ASK_ABOVE:
        s, cid, i, j = top
        out.update(status="ask", body=_strip_cues(tokens, i, j))
        out["note"] = "Not sure which chemist this is. Please choose."
    else:
        out["note"] = "No chemist name was heard. Please choose the chemist."
    return out


# ------------------------------------------------------------------ what the owner wants done
PAY_CUE = re.compile(r"\b(paid|payment|pay|diye|diya|di|jama|bhare|bhara|received|mila|mile|aaye|aaya|deposit|"
                     r"transferred|clear)\b|भरले|दिले|दिल्या|जमा|मिळाले|मिळाली|दिए|दिया|भरे|दिले", re.I)
BAL_CUE = re.compile(r"\b(baaki|bakaya|kitna|kitne|balance|outstanding|dues?|hisab|status)\b|बाकी|किती|हिशोब", re.I)
MODES = [("UPI", r"\b(upi|gpay|google\s*pay|phonepe|paytm)\b"), ("Cash", r"\b(cash|naqad|rokh[ae]?)\b|नकद|रोख"),
         ("Cheque", r"\b(cheque|check)\b|चेक"), ("Bank transfer", r"\b(neft|rtgs|imps|bank|transfer)\b|बँक|बैंक")]
MULT = {"k": 1000, "hazaar": 1000, "hajar": 1000, "hazar": 1000, "thousand": 1000, "हजार": 1000, "हज़ार": 1000,
        "lakh": 100000, "lac": 100000, "लाख": 100000}
AMOUNT = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(k|hazaar|hajar|hazar|thousand|lakh|lac|हजार|हज़ार|लाख)?(?![\w])", re.I)


def parse_amount(text):
    """First money amount in the text: "20000", "₹20,000", "20 hazaar", "bees hazaar", "1.5 lakh". None if absent."""
    t = normalise_text(text.replace("₹", " ").replace("Rs.", " ").replace("Rs", " "))
    for m in AMOUNT.finditer(t):
        n = float(m.group(1).replace(",", ""))
        mult = MULT.get((m.group(2) or "").lower(), 1)
        if n * mult >= 1:
            return n * mult
    return None


def parse_payment(text):
    amount = parse_amount(text)
    mode = next((name for name, pat in MODES if re.search(pat, text, re.I)), "")
    return dict(amount=amount, mode=mode)


def interpret(text, customers):
    """parse_command plus what the owner wants: an order (default), a payment received, or a balance question."""
    res = parse_command(text, customers)
    res["intent"], res["payment"] = "order", None
    if res["status"] == "refused":
        res["intent"] = "approve"
        return res
    body = res["body"]
    has_order_words = bool(re.search(rf"(?<![\wऀ-ॿ]){UNITS}(?![\wऀ-ॿ])", body, re.I))
    if not has_order_words and PAY_CUE.search(body) and (parse_amount(body) or not re.search(r"\d", body)):
        res["intent"], res["payment"] = "payment", parse_payment(body)
    elif not has_order_words and BAL_CUE.search(body):
        res["intent"] = "balance"
    return res


def listen(sie, audio_path=None, language=None, typed=None, customers=None):
    """Turn a spoken command into (transcript, source) and parse it.

    language: "hi", "mr" or None (let the speech model detect it).
    typed: what was said, as text, for testing without a microphone or when SIE is offline.
    """
    from . import data as D
    customers = customers or D.load()["customers"]
    if typed and typed.strip():
        text, source = typed.strip(), "typed transcript"
    else:
        text, source = sie.transcribe(audio_path, language) if (sie and audio_path) else (None, "offline")
        source = f"transcribed ({source})" if text else "offline"
    res = interpret(text or "", customers)
    if not text:
        res["note"] = ("Speech to text needs SIE (no key found). Type what you said instead."
                       if source == "offline" else "Nothing was heard. Try again.")
    res["source"] = source
    return res


def build_order(customers, customer_id, body):
    """The order the agent processes after a voice command. Its text is already transcribed."""
    c = customers[customer_id]
    return dict(order_id="VOICE", customer_id=customer_id, channel="voice", language=c["language"], raw=body)
