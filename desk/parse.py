"""Turn a messy order message into [(name_text, qty)] lines.

Reads orders however they are phrased: English, Hinglish, Marathi, Devanagari digits, spoken number
words ("twenty five", "pandrah", "वीस"), every order of quantity / unit / medicine
("20 strips of Dolo", "5 ORS packets", "Dolo 650 - 20", "Dolo x 20", "Dolo 650 ke 20 patte"),
bullets, chit tables, and several lines with or without a joiner between them.

How it works: split the message into pieces, tag every word (number, unit, multiplier, filler,
medicine word), find the quantity anchors in each piece, and give each anchor the medicine words
that sit on its side. When there is no clear quantity it keeps the line with qty=None so the desk asks.
"""
import re

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_W = r"[\wऀ-ॿ]"

# words that are numbers and nothing else (Marathi, Hindi, roman and Devanagari)
NUMBER_WORDS = {
    "don": 2, "dho": 2, "teen": 3, "tin": 3, "char": 4, "paach": 5, "pach": 5, "panch": 5, "paanch": 5, "paanc": 5, "pancha": 5, "saha": 6, "chhe": 6, "chhah": 6, "saat": 7,
    "aath": 8, "nau": 9, "dahaa": 10, "daha": 10, "dha": 10, "dah": 10, "dhaa": 10, "das": 10, "akra": 11, "gyarah": 11, "bara": 12, "barah": 12,
    "tera": 13, "terah": 13, "chaudah": 14, "pandhra": 15, "pandrah": 15, "solah": 16, "vees": 20, "bees": 20,
    "pachvees": 25, "pachees": 25, "pachchis": 25, "tees": 30, "chalis": 40, "chaalis": 40, "pannas": 50,
    "pachas": 50, "pachaas": 50, "saath": 60, "sau": 100, "shambhar": 100,
    "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "पांच": 5, "पाँच": 5, "सहा": 6, "छह": 6, "छे": 6, "सात": 7, "आठ": 8,
    "नऊ": 9, "दहा": 10, "दस": 10, "अकरा": 11, "ग्यारह": 11, "बारा": 12, "बारह": 12, "तेरा": 13, "तेरह": 13,
    "चौदह": 14, "पंधरा": 15, "पंद्रह": 15, "सोलह": 16, "वीस": 20, "बीस": 20, "पंचवीस": 25, "पच्चीस": 25,
    "तीस": 30, "चाळीस": 40, "चालीस": 40, "पन्नास": 50, "पचास": 50, "साठ": 60, "शंभर": 100, "सौ": 100,
}
# numbers that are also ordinary words ("bhej do" = send, "ek order" = an order): a number only before a unit
AMBIGUOUS_NUMBER_WORDS = {"do": 2, "दो": 2, "ek": 1, "एक": 1}
GIVE_VERBS = {"bhej", "bhejo", "bhejna", "bhejiye", "bhejdo", "de", "dena", "kar", "karo", "kardo", "pathva",
              "pathav", "भेज", "दे", "कर", "पाठवा", "भेजो"}

_EN_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
_EN_TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
             "seventeen": 17, "eighteen": 18, "nineteen": 19}
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
            "eighty": 80, "ninety": 90}
_EN = {**_EN_UNITS, **_EN_TEENS, **_EN_TENS, "hundred": 100}

UNIT_WORDS = (r"patte|patta|pattey|pattay|strips?|stripes?|trips?|tips?|pkts?|packets?|packs?|box(?:es)?|bottles?|tubes?|sachets?|vials?|"
              r"nos|pcs|pc|pieces?|units?|"
              r"पट्टे|पट्टा|पत्ते|पत्ता|पट्ट्या|स्ट्रिप|स्ट्रीप|पॅकेट|पैकेट|पाकीट|बॉक्स|डबे|डब्बे|बाटली|बाटल्या|नग")
UNITS = rf"(?:{UNIT_WORDS})"
_UNIT_RE = re.compile(rf"^(?:{UNIT_WORDS})$", re.I)
_UNIT_AHEAD = re.compile(rf"\s*-?\s*{UNITS}(?!{_W})", re.I)
SPLIT = re.compile(r"\s*(?:,|;|\n|\s\+\s|\s&\s|\baur\b|\bani\b|\band\b|\bplus\b|\balso\b|\.\s+|"
                   r"(?<=\s)(?:और|आणि|आनी|यानी|अणि)(?=\s))\s*", re.I)
FILLERS = {"je", "jo", "mein", "me", "main", "ko", "jahiye", "jahie", "jahiye", "chahiya", "chahiye", "में", "मे", "को",
           "जहिए", "चाहीए", "चाहिये", "चाहीये", "ke", "ka", "ki", "che", "chi", "cha", "chya", "wala", "wale", "wali", "vala", "chahiye",
           "chahie", "chahiyo", "hava", "hawa", "aahet", "ahe", "bhej", "bhejo", "bhejna", "bhejiye", "bhejdo",
           "dena", "de", "do", "pathva", "pathav", "pathvaa", "bhaiya", "dada", "sir", "bhai", "urgent", "urgently",
           "kal", "subah", "tak", "udya", "sakali", "please", "pls", "plz", "patte", "strip", "strips",
           "jaldi", "immediately", "asap", "hai", "hain", "ji", "thanks", "thank", "you", "ok", "okay", "aaj",
           "today", "tomorrow", "kardo", "karo", "kindly", "hamein", "humein", "mala", "mujhe", "hame",
           # English ("In Gajanan Medicals, we need ORS 10 packets", "please send me 20 strips of Dolo")
           "we", "i", "ordered", "have", "has", "had", "placed", "need", "needs", "want", "wants", "require",
           "required", "send", "me", "us", "get", "give", "our", "my", "the", "a", "an", "of", "in", "for",
           "from", "to", "order", "total", "more", "add", "with", "x", "×", "*",
           "चे", "चा", "ची", "चं", "वाला", "वाले", "हवे", "आहेत", "पाठवा", "भेजो", "दादा", "भैया", "का", "के", "की",
           "चाहिए", "हवा", "आहे", "दे", "दो", "भेज", "कृपया", "ek", "एक",
           "मला", "आम्हाला", "मुझे", "हमें", "हमको", "भेजें", "भेजिए", "भेजना", "ऑर्डर", "आर्डर", "पाहिजे", "पाहिजेत",
           "लागतील", "लागेल", "द्या", "pahije", "pahijet", "lagtil", "lagel", "dya", "amhala", "aamhala",
           "qty", "quantity", "qnty", "qnt", "pack", "packs",
           "bola", "bole", "bolo", "boli", "kaha", "kaho", "said", "says", "told", "sangitla", "sangitle", "mhanale",
           "mhanto", "boleche"}


def _combine(words):
    """['twenty','five'] -> [25]; ['five','six'] -> [5, 6]; ['two','hundred'] -> [200]."""
    out, cur, last = [], 0, None
    for w in words:
        v = _EN[w]
        if w == "hundred":
            if last == "hundred":
                out.append(cur)
                cur, last = 0, None
            cur = (cur or 1) * 100
            last = "hundred"
            continue
        kind = "unit" if w in _EN_UNITS else "teen" if w in _EN_TEENS else "tens"
        bad = (kind == "unit" and last in ("unit", "teen")) or (kind != "unit" and last in ("unit", "teen", "tens"))
        if bad:
            out.append(cur)
            cur = 0
        cur += v
        last = kind
    out.append(cur)
    return out


def _english_numbers(text):
    """'twenty five' -> '25', 'two hundred' -> '200', 'ten' -> '10'."""
    parts = re.split(r"(\W+)", text)  # words at even places, separators at odd places
    out, i = [], 0
    while i < len(parts):
        if parts[i].lower() not in _EN:
            out.append(parts[i])
            i += 1
            continue
        j, run = i, [parts[i].lower()]
        while j + 2 < len(parts) and parts[j + 1] in (" ", "-") and parts[j + 2].lower() in _EN:
            j += 2
            run.append(parts[j].lower())
        if run == ["one"] and not _UNIT_AHEAD.match("".join(parts[j + 1:j + 4])):
            out.append(parts[i])  # "one" on its own is just a word
        else:
            out.append(" ".join(str(n) for n in _combine(run)))
        i = j + 1
    return "".join(out)


def normalise_text(text):
    text = text.translate(DEV_DIGITS)
    text = _english_numbers(text)
    for word, num in NUMBER_WORDS.items():
        text = re.sub(rf"(?<!{_W}){re.escape(word)}(?!{_W})", str(num), text, flags=re.I)
    amb = "|".join(re.escape(w) for w in AMBIGUOUS_NUMBER_WORDS)
    to_num = lambda w: str(AMBIGUOUS_NUMBER_WORDS[w.lower()])
    # before a unit: "do patte", "ek strip"
    text = re.sub(rf"(?<!{_W})({amb})(?=\s*-?\s*{UNITS}(?!{_W}))", lambda m: to_num(m.group(1)), text, flags=re.I)
    # at the start of a line: "do Combiflam strips", "ek Dolo packet" (but not "bhej do Dolo strips")
    def _before_name(m):
        prev = re.findall(r"\S+", text_so_far[:m.start()])[-1:]
        if prev and prev[0].strip(".,;:").lower() in GIVE_VERBS:
            return m.group(0)
        return to_num(m.group(1))
    text_so_far = text
    text = re.sub(rf"(?<!{_W})({amb})(?!\s+(?:order|ऑर्डर))(?=(?:\s+(?!\d+(?!{_W}))[^\s,;&+]*[^\s,;.&+]){{1,3}}(?:\s+\d+)?\s+{UNITS}(?!{_W}))", _before_name, text, flags=re.I)
    # after a dash, colon, x or inside brackets: "Dolo - do", "Dolo (do)", "Dolo x do"
    text = re.sub(rf"([-–—:×xX]\s*|\(\s*)({amb})(?!{_W})", lambda m: m.group(1) + to_num(m.group(2)), text, flags=re.I)
    # last word of a piece after a medicine word or a number: "Dolo 650 do" (but not "bhej do", "send do")
    end = r"(?=\s*(?:$|[,;.\n&+)]|\b(?:and|aur|ani|plus|also)\b))"

    def _trailing(m):
        if m.group(1).strip(".,;:()").lower() in FILLERS:
            return m.group(0)
        return f"{m.group(1)} {to_num(m.group(2))}"
    text = re.sub(rf"(?<!{_W})(\S+)\s+({amb})(?!{_W}){end}", _trailing, text, flags=re.I | re.M)
    return text


def clean_name(s):
    s = re.sub(r"[^\w\s\.ऀ-ॿ+]", " ", s)
    toks = [t for t in s.split() if t.lower().strip(".") not in FILLERS]
    return " ".join(toks).strip()


def flatten_ocr(text):
    """OCR can come back as an HTML table or Markdown. Make it plain lines: one row per line,
    cells joined with ' - '."""
    import html
    if re.search(r"<\s*(table|tr)\b", text, re.I):
        rows = []
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", text, re.I | re.S):
            cells = [re.sub(r"<[^>]+>", " ", c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.I | re.S)]
            cells = [re.sub(r"\s+", " ", html.unescape(c)).strip() for c in cells]
            cells = [c for c in cells if c]
            line = ""
            for c in cells:
                if not line:
                    line = c
                elif line.rstrip().endswith("-") or c.lstrip().startswith("-"):
                    line = f"{line} {c}"
                else:
                    line = f"{line} - {c}"
            if line:
                rows.append(line)
        text = "\n".join(rows)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"^\s*[|#*>-]+\s*", "", text, flags=re.M)
    return html.unescape(text).replace("|", " - ")



def _tokens(seg):
    """Split one piece into (text, kind) with kind in NUM, UNIT, X, WORD."""
    seg = re.sub(r"^\s*(?:\d+\s*[.)]\s+|[-•*·▪‣–—]\s+)", "", seg)                   # bullet
    seg = re.sub(rf"(\d)\s*-\s*(?={UNITS}(?!{_W}))", r"\1 ", seg, flags=re.I)         # 5-strips
    seg = re.sub(rf"(\d)(?={UNITS}(?!{_W}))", r"\1 ", seg, flags=re.I)                # 20strips
    seg = re.sub(r"(\d+)\s*[xX×*](?![\wऀ-ॿ])", r"\1 x ", seg)                        # 20x
    seg = re.sub(r"(?<![\wऀ-ॿ])[xX×*]\s*(\d+)", r" x \1", seg)                        # x20
    seg = re.sub(r"\(\s*(\d+)\s*\)", r" - \1 ", seg)                                  # (20)
    seg = re.sub(r"(?<![\wऀ-ॿ])(?:qty|quantity|qnty|qnt)\s*[-:=.]?\s*(\d+)", r" - \1 ", seg, flags=re.I)  # qty 20
    seg = re.sub(r"\s[@=]\s*(\d+)", r" - \1 ", seg)                                 # @ 20
    toks = []
    for t in seg.split():
        if t in ("-", "–", "—", ":"):
            toks.append((t, "SEP"))
            continue
        lead_sep = re.fullmatch(r"[-–—](\d+)", t)
        if lead_sep:
            toks += [("-", "SEP"), (lead_sep.group(1), "NUM")]
            continue
        colon = t.endswith(":")
        t = t.strip(".,:;()[]{}\"'“”‘’!?-–—_")
        if not t:
            continue
        if re.fullmatch(r"\d+", t):
            toks.append((t, "NUM"))
        elif _UNIT_RE.match(t):
            toks.append((t, "UNIT"))
        elif t in ("x", "X", "×", "*"):
            toks.append((t, "X"))
        else:
            toks.append((t, "WORD"))
        if colon:
            toks.append((":", "SEP"))
    return toks


def _is_filler(tok):
    return tok[1] == "WORD" and tok[0].lower().strip(".") in FILLERS


def _name_from(toks):
    """Medicine words and strength numbers, in order, without fillers, units and multipliers."""
    keep = [t[0] for t in toks if t[1] == "NUM" or (t[1] == "WORD" and not _is_filler(t))]
    return clean_name(" ".join(keep))


def _has_name(toks):
    return any(t[1] == "WORD" and not _is_filler(t) for t in toks)


SOFT_UNITS = {"tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules", "टॅब", "गोळ्या", "गोळी", "टैबलेट"}


def _read_piece(seg):
    toks = _tokens(seg)
    # "Dolo 650 20 tabs": loose tablets, not strips. Keep the line and ask how many strips.
    for i in range(len(toks) - 1):
        if toks[i][1] == "NUM" and toks[i + 1][1] == "WORD" and toks[i + 1][0].lower() in SOFT_UNITS:
            name = _name_from(toks[:i] + toks[i + 2:])
            if name and re.search(r"[A-Za-z\u0900-\u097F]", name) and len(name) > 2:
                return [dict(text=seg, name=name, qty=None)]
            return []
    n = len(toks)
    anchors = []  # (start, end, qty, kind)
    i = 0
    while i < n:
        if toks[i][1] == "UNIT" and i + 1 < n and toks[i + 1][1] == "NUM" and not (i and toks[i - 1][1] == "NUM"):
            anchors.append((i, i + 1, int(toks[i + 1][0]), "std"))             # "Dolo 650 strips 20"
            i += 2
            continue
        if toks[i][1] == "NUM":
            unit_then_number = (i + 2 < n and toks[i + 2][1] == "NUM"
                                and all(_is_filler(t) or t[1] == "SEP" for t in toks[i + 3:]))   # "Dolo 650 strips 20"
            if i + 1 < n and toks[i + 1][1] == "UNIT" and not unit_then_number:
                anchors.append((i, i + 1, int(toks[i][0]), "std"))
                i += 2
                continue
            sep_end = anchors[-1][1] + 1 if anchors else 0
            if (i >= 2 and toks[i - 1][1] in ("SEP", "X") and _has_name(toks[sep_end:i - 1])
                    and not (i + 1 < n and toks[i + 1][1] in ("NUM", "SEP"))):
                # "Dolo 650 - 20 Pantop 40 - 10", "Dolo x 20 Pantop x 10" (the next line with no joiner)
                anchors.append((i - 1, i, int(toks[i][0]), "std"))
                i += 1
                continue
            j = i + 1
            while j < n and toks[j][1] == "WORD" and j - i <= 5:
                j += 1
            last_end = anchors[-1][1] + 1 if anchors else 0
            starts_here = not _has_name(toks[last_end:i])
            if (starts_here and _has_name(toks[i + 1:j]) and j + 1 < n and toks[j][1] == "NUM"
                    and toks[j + 1][1] == "UNIT"):                             # "5 Dolo 650 patte"
                anchors.append((i, j + 1, int(toks[i][0]), "inner"))
                i = j + 2
                continue
            if j < n and toks[j][1] == "UNIT" and _has_name(toks[i + 1:j]):   # "5 ORS packets"
                anchors.append((i, j, int(toks[i][0]), "inner"))
                i = j + 1
                continue
        i += 1
    out = []
    if anchors:
        name_first = _has_name(toks[:anchors[0][0]])
        for k, (a, b, qty, kind) in enumerate(anchors):
            if kind == "inner":
                name = _name_from(toks[a + 1:b])
            elif name_first:
                prev_end = anchors[k - 1][1] + 1 if k else 0
                name = _name_from(toks[prev_end:a])
            else:
                next_start = anchors[k + 1][0] if k + 1 < len(anchors) else n
                name = _name_from(toks[b + 1:next_start])
            if name and qty > 0 and re.search(r"[A-Za-zऀ-ॿ]", name):
                out.append(dict(text=seg, name=name, qty=qty))
        return out

    # "Dolo 650 x 20" / "20 x Dolo 650"
    for i, t in enumerate(toks):
        if t[1] != "X":
            continue
        if i + 1 < n and toks[i + 1][1] == "NUM" and _has_name(toks[:i]):
            name, qty = _name_from(toks[:i]), int(toks[i + 1][0])
        elif i and toks[i - 1][1] == "NUM" and _has_name(toks[i + 1:]):
            name, qty = _name_from(toks[:i - 1] + toks[i + 1:]), int(toks[i - 1][0])
        else:
            continue
        if name and qty > 0:
            return [dict(text=seg, name=name, qty=qty)]

    # "Dolo 650 -" : a dash with nothing after it means the quantity was not written, so ask
    tail = list(toks)
    while tail and _is_filler(tail[-1]):
        tail.pop()
    if tail and tail[-1][1] == "SEP":
        name = _name_from(tail[:-1])
        if name and re.search(r"[A-Za-z\u0900-\u097F]", name) and len(name) > 2:
            return [dict(text=seg, name=name, qty=None)]
        return []
    # words after the quantity ("... 20 chahiye", "... (20) urgently") are not part of the line
    core = list(toks)
    while core and (core[-1][1] == "SEP" or _is_filler(core[-1])):
        core.pop()
    # "Dolo 650 - 20", "Dolo: 20", "Dolo (20)"
    if len(core) >= 3 and core[-1][1] == "NUM" and core[-2][1] == "SEP" and _has_name(core[:-2]):
        name = _name_from(core[:-2])
        if name and int(core[-1][0]) > 0 and re.search(r"[A-Za-zऀ-ॿ]", name):
            return [dict(text=seg, name=name, qty=int(core[-1][0]))]
    live = [t for t in toks if not _is_filler(t) and t[1] != "SEP"]
    # "5 Dolo 650", "20 of Dolo"
    if live and live[0][1] == "NUM" and _has_name(live[1:]):
        k = toks.index(live[0])
        name = _name_from(toks[k + 1:])
        if name and int(live[0][0]) > 0:
            return [dict(text=seg, name=name, qty=int(live[0][0]))]
    # "Dolo 650 20", "Pan 40"
    if len(core) >= 2 and core[-1][1] == "NUM" and _has_name(core[:-1]):
        name = _name_from(core[:-1])
        if name and int(core[-1][0]) > 0 and re.search(r"[A-Za-zऀ-ॿ]", name):
            return [dict(text=seg, name=name, qty=int(core[-1][0]))]

    # Last resort: a medicine word and a number that do not fit any pattern ("Pantop 40 ke 40 tipz"): keep
    # the line with no quantity so the desk asks, instead of silently dropping what was said.
    if any(t[1] == "NUM" for t in toks) and _has_name(toks) and not any(t[1] == "UNIT" for t in toks):
        name = _name_from(toks)
        if name and re.search(r"[A-Za-z\u0900-\u097F]", name) and len(name) > 2:
            return [dict(text=seg, name=name, qty=None)]
    # The quantity was not heard or read ("दापत्ते", "d5"): keep the line and ask.
    cut = next((i for i, t in enumerate(toks) if t[1] == "UNIT"), None)
    if cut is None:
        md = re.search(r"\s[-–—]\s*\S*\s*$", seg)
        if md:
            name = _name_from(_tokens(seg[:md.start()]))
            if name and re.search(r"[A-Za-zऀ-ॿ]", name) and len(name) > 2:
                return [dict(text=seg, name=name, qty=None)]
        return []
    name = _name_from(toks[:cut])
    if name and re.search(r"[A-Za-zऀ-ॿ]", name) and len(name) > 2:
        return [dict(text=seg, name=name, qty=None)]
    return []


def parse_lines(raw):
    """Return list of dicts: {text, name, qty}, one per ordered medicine."""
    text = normalise_text(flatten_ocr(raw.replace("\r", "")))
    text = re.sub(r"[\"“”'‘’]+\s*$", "", text, flags=re.M)  # ditto marks and stray quotes at line end
    text = re.sub(r"(?m)^\s*(?:\d+\s*[.)]\s+|[-•*·▪‣–—]\s+)", "", text)   # list bullets: "1. ", "2) ", "- "
    segs = [s.strip() for s in SPLIT.split(text) if s and s.strip()]
    segs = _rejoin(segs)
    out = []
    for seg in segs:
        out.extend(_read_piece(seg))
    return out


def _kind_of(seg):
    """'qty' for a piece that is only a quantity ("20 strips"), 'name' for a piece that is only a
    medicine ("Dolo 650"), 'line' for a complete line, '' for chatter."""
    toks = _tokens(seg)
    has_name = _has_name(toks)
    live = [t for t in toks if not _is_filler(t) and t[1] != "SEP"]
    if len(live) == 1 and live[0][1] == "NUM":
        return "num"
    has_unit_qty = any(t[1] == "NUM" and i + 1 < len(toks) and toks[i + 1][1] == "UNIT" for i, t in enumerate(toks)) or \
        any(t[1] == "UNIT" and i + 1 < len(toks) and toks[i + 1][1] == "NUM" for i, t in enumerate(toks))
    if not has_name and has_unit_qty and not any(t[1] == "WORD" and not _is_filler(t) for t in toks):
        return "qty"
    if has_name and not has_unit_qty and not any(t[1] in ("X", "SEP") for t in toks):
        # a name with a bare strength ("Dolo 650") but no quantity; two or more numbers means a chit line
        nums = sum(1 for t in toks if t[1] == "NUM")
        return "name" if nums <= 1 and not any(t[1] == "UNIT" for t in toks) else "line"
    return "line" if has_name else ""


def _rejoin(segs):
    """"Dolo 650, 20 strips" and "20 strips, Dolo 650": a comma between the medicine and its quantity
    (speech models write them that way) must not split the line in two."""
    kinds = [_kind_of(s) for s in segs]
    out, i = [], 0
    while i < len(segs):
        if kinds[i] == "name" and i + 1 < len(segs) and kinds[i + 1] in ("qty", "num"):
            out.append(segs[i] + " " + segs[i + 1])
            i += 2
        elif kinds[i] == "qty" and i + 1 < len(segs) and kinds[i + 1] == "name":
            out.append(segs[i] + " " + segs[i + 1])
            i += 2
        else:
            out.append(segs[i])
            i += 1
    return out
