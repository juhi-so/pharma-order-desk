"""Turn a messy order message into [(name_text, qty)] lines.

Handles Hinglish and Marathi, Devanagari digits, spoken number words,
"patte"/"strip" units, and chit style "Name  qty" or "Name - qty".
"""
import re

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

NUMBER_WORDS = {
    # Marathi (roman and Devanagari)
    "ek": 1, "don": 2, "teen": 3, "char": 4, "paach": 5, "pach": 5, "saha": 6, "saat": 7,
    "aath": 8, "nau": 9, "dahaa": 10, "daha": 10, "pandhra": 15, "vees": 20, "pannas": 50,
    "एक": 1, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "सहा": 6, "सात": 7, "आठ": 8, "नऊ": 9,
    "दहा": 10, "पंधरा": 15, "वीस": 20, "पन्नास": 50,
    # Hindi
    "do": 2, "panch": 5, "das": 10, "pandrah": 15, "bees": 20, "pachas": 50,
    "दो": 2, "पांच": 5, "दस": 10, "बीस": 20, "पचास": 50,
}
UNITS = r"(?:patte|patta|pattey|strips?|pkts?|packets?|box(?:es)?|bottles?|tubes?|पट्टे|पट्टा|पत्ते|पत्ता|पट्ट्या|स्ट्रिप|स्ट्रीप)"
SPLIT = re.compile(r"\s*(?:,|;|\n|\baur\b|\bani\b|\band\b|(?<=\s)(?:और|आणि|आनी|यानी|अणि)(?=\s))\s*", re.I)
FILLERS = {"ke", "ka", "ki", "che", "chi", "cha", "chya", "wala", "wale", "wali", "vala", "chahiye",
           "chahie", "chahiyo", "have", "hava", "hawa", "aahet", "ahe", "bhej", "bhejo", "bhejna",
           "dena", "de", "do", "pathva", "pathav", "bhaiya", "dada", "sir", "bhai", "urgent",
           "kal", "subah", "tak", "udya", "sakali", "please", "pls", "patte", "strip", "strips",
           "चे", "चा", "ची", "चं", "वाला", "वाले", "हवे", "आहेत", "पाठवा", "भेजो", "दादा", "भैया", "का", "के", "की"}


def normalise_text(text):
    text = text.translate(DEV_DIGITS)
    for word, num in NUMBER_WORDS.items():
        text = re.sub(rf"(?<![\wऀ-ॿ]){re.escape(word)}(?![\wऀ-ॿ])", str(num),
                      text, flags=re.I)
    return text


def clean_name(s):
    s = re.sub(r"[^\w\s\.ऀ-ॿ+]", " ", s)
    toks = [t for t in s.split() if t.lower() not in FILLERS]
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


def parse_lines(raw):
    """Return list of dicts: {text, name, qty, source_segment}."""
    text = normalise_text(flatten_ocr(raw.replace("\r", "")))
    text = re.sub(r"[\"“”'‘’]+\s*$", "", text, flags=re.M)  # ditto marks and stray quotes at line end
    # chit lines: "Name - qty" or "Name   qty"
    out = []
    for seg in [s for s in SPLIT.split(text) if s and s.strip()]:
        seg = seg.strip()
        m = re.search(rf"(\d+)\s*{UNITS}", seg, re.I)
        if m:
            qty = int(m.group(1))
            name = clean_name(seg[:m.start()])
        else:
            m2 = re.search(r"\s[-–—:]\s*(\d+)\s*$", seg)
            m_unit = re.search(rf"{UNITS}", seg, re.I)
            m_dash = re.search(r"\s[-–—]\s*\S*\s*$", seg)
            if m2:
                qty = int(m2.group(1))
                name = clean_name(seg[:m2.start()])
            elif m_unit or m_dash:
                # The quantity was not heard or read ("दापत्ते", "d5"): keep the line and ask.
                cut = m_unit.start() if m_unit else m_dash.start()
                name = clean_name(seg[:cut])
                if name and re.search(r"[A-Za-z\u0900-\u097F]", name) and len(name) > 2:
                    out.append(dict(text=seg, name=name, qty=None))
                continue
            else:
                m3 = re.match(r"^(.*?[A-Za-zऀ-ॿ][^\d]*(?:\d+(?:\.\d+)?)?[^\d]*?)\s+(\d+)\s*$", seg)
                if not m3:
                    continue
                name, qty = clean_name(m3.group(1)), int(m3.group(2))
        if name and qty and qty > 0 and re.search(r"[A-Za-zऀ-ॿ]", name):
            out.append(dict(text=seg, name=name, qty=qty))
    return out
