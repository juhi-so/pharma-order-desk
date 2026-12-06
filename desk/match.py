"""Match a messy medicine name to a catalogue SKU, with a confidence score.

Three outcomes, set by thresholds in data/rules.json:
  matched   confidence >= auto_accept
  ask       between no_match and auto_accept, or a prefix clash such as "Pan 40"
  no_match  below no_match: the agent says so instead of guessing
"""
import re
from difflib import SequenceMatcher

DEV = re.compile(r"[ऀ-ॿ]")
_C = dict(zip("कखगघचछजझटठडढणतथदधनपफबभमयरलवशषसहळ",
              ["k", "kh", "g", "gh", "ch", "chh", "j", "jh", "t", "th", "d", "dh", "n", "t", "th", "d",
               "dh", "n", "p", "f", "b", "bh", "m", "y", "r", "l", "v", "sh", "sh", "s", "h", "l"]))
_V = {"अ": "a", "आ": "aa", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai", "ओ": "o",
      "औ": "au", "ॲ": "a", "ऑ": "o", "ऍ": "e", "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
      "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o", "ं": "n", "ँ": "n"}


def translit(s):
    return "".join(_C.get(ch) or _V.get(ch) or ("" if ch == "्" else ch) for ch in s)


def skeleton(s):
    s = s.replace("ph", "f").replace("c", "k").replace("q", "k").replace("z", "j").replace("w", "v")
    return re.sub(r"[aeiouy\s]", "", s)


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9. ]", " ", translit(s.lower()))).strip()


def _nums(s):
    return set(re.findall(r"\d+(?:\.\d+)?", s))


def _score(q, cand, devanagari):
    r = SequenceMatcher(None, q, cand).ratio()
    if devanagari:
        r = max(r, SequenceMatcher(None, skeleton(q), skeleton(cand)).ratio() * 0.95)
    s = r * r  # squaring punishes near-misses like zinetac vs rantac
    # A shared strength number ("150") must not rescue a different brand name.
    aq, ac = re.sub(r"[\d. ]+", " ", q).strip(), re.sub(r"[\d. ]+", " ", cand).strip()
    if aq and ac:
        ar = SequenceMatcher(None, aq, ac).ratio()
        if devanagari:
            ar = max(ar, SequenceMatcher(None, skeleton(aq), skeleton(ac)).ratio() * 0.95)
        a = ar ** 2
        if a < 0.5:
            s = min(s, a)
    # Speech or OCR often garbles the tail ("dolo siksrutti") but keeps the brand word. If the
    # first word clearly matches a brand, surface it as a candidate to confirm, never auto-accept.
    qt, ct = q.split(), cand.split()
    if len(qt) > 1 and ct:
        f = SequenceMatcher(None, qt[0], ct[0]).ratio()
        if f >= 0.85 and len(qt[0]) >= 4:
            s = max(s, 0.65 * f * f)
    return s


def _short_form_scores(q, catalogue, exclude=None):
    """Handwriting and speech shorten and garble names: "Azu" for Azithral, "Celien" for Cetirizine,
    "Amy 625" for Augmentin 625. A score for how well a short, rough name fits the START of a brand, its
    generic name or a nickname, plus a hint from a strength number that only one product has.
    It only ever lifts a candidate into the 'ask' band (capped at 0.7): the owner sees "did you mean" and
    confirms. It can never produce an automatic match."""
    words = q.split()
    w = next((t for t in words if t.isalpha()), "")
    if len(w) < 2:
        return {}
    nq = _nums(q)
    out = {}
    for sku, med in catalogue.items():
        if exclude and sku in exclude:
            continue
        bnums = _nums(norm(med["brand"]))
        names = [norm(med["brand"]).split()[0:1], norm(med["generic"]).split()[0:1]]
        names += [norm(a).split()[0:1] for a in med["alias_list"]]
        best = 0.0
        for nm in names:
            cw = nm[0] if nm else ""
            if len(cw) < 2 or not cw.isalpha() or w[0] != cw[0]:
                continue
            pre = 0
            while pre < min(len(w), len(cw)) and w[pre] == cw[pre]:
                pre += 1
            r = max(SequenceMatcher(None, w, cw[:len(w)]).ratio(), SequenceMatcher(None, w, cw[:len(w) + 1]).ratio())
            sc = 0.6 * r + 0.1 + (0.1 if pre >= 2 else 0.0)
            best = max(best, sc)
        shared = nq & bnums
        if shared and w[0] == norm(med["brand"])[0]:
            unique = sum(1 for m in catalogue.values() if shared & _nums(norm(m["brand"]))) == 1
            best = max(best, 0.68 if unique else 0.55)   # same first letter and the strength that only this product has
        elif nq and bnums and best:
            best -= 0.15                                  # a different strength is a reason to rank it lower
        if best >= 0.5:
            out[sku] = min(best, 0.7)
    return out


def match(query, catalogue, thresholds, sie=None, learned=None, exclude=None):
    """Return dict(query, sku, brand, confidence, status, alternatives, via)."""
    dev = bool(DEV.search(query))
    q = norm(query)
    if learned and q in learned and learned[q] in catalogue:
        sku = learned[q]
        return dict(query=query, sku=sku, brand=catalogue[sku]["brand"], confidence=1.0, status="matched",
                    via="learned short form",
                    alternatives=[dict(sku=sku, brand=catalogue[sku]["brand"], score=1.0)],
                    plausible=[dict(sku=sku, brand=catalogue[sku]["brand"], score=1.0)])
    scored, best_cand = [], {}
    for sku, med in catalogue.items():
        if exclude and sku in exclude:  # the buyer said "no, not that one"
            continue
        cands = [norm(med["brand"]), norm(med["generic"])] + [norm(a) for a in med["alias_list"]]
        # A nickname followed by the medicine's own strength is the same thing: "azee 500".
        num = re.findall(r"\d+(?:\.\d+)?", med["brand"])
        if num:
            cands += [f"{norm(a)} {num[0]}" for a in med["alias_list"] if not re.search(r"\d", a)]
        s, c_best = max((_score(q, c, dev), c) for c in cands if c)
        best_cand[sku] = c_best
        scored.append((s, sku))
    scored.sort(reverse=True)
    if not dev and scored[0][0] < thresholds["auto_accept_confidence"]:
        lift = _short_form_scores(q, catalogue, exclude)
        if lift:
            scored = sorted([(max(sc, lift.get(k, 0.0)), k) for sc, k in scored], reverse=True)
    top = [(s, k) for s, k in scored[:3]]
    best_s, best_sku = top[0]
    fuzzy_best = best_s
    via = "fuzzy"

    # Optional: let SIE's reranker break ties in the uncertain band.
    lo, hi = thresholds["no_match_below"], thresholds["auto_accept_confidence"]
    plaus = [t for t in top if t[0] >= lo]
    if sie is not None and sie.live and lo <= best_s < hi and len(plaus) >= 2:
        # Only plausible candidates are reranked, so a poor guess can never be promoted to the top.
        labels = [f"{catalogue[k]['brand']} {catalogue[k]['generic']} {catalogue[k]['strength']}" for _, k in plaus]
        rr = sie.rerank(query, labels)
        if rr:
            order = sorted(range(len(plaus)), key=lambda i: rr[i], reverse=True)
            top = [plaus[i] for i in order] + [t for t in top if t[0] < lo]
            best_sku = top[0][1]
            best_s = fuzzy_best  # the reranker orders candidates; it must not lower the confidence
            via = "fuzzy+rerank"

    status = "matched" if best_s >= hi else ("ask" if best_s >= lo else "no_match")

    # A near-match is not the same brand. Two things a similarity score cannot see:
    #  1. the first word has to agree ("Montek LC" is not "Montair LC", though the rest is identical);
    #  2. a variant letter the buyer left out ("Glycomet 500" is not "Glycomet 500 SR").
    # Either way the agent asks. An exact name, alias or learned short form is exempt.
    if status == "matched" and not dev and best_s < 0.99 and q.split():
        qt, bt = q.split(), best_cand[best_sku].split()
        qf, bf = qt[0], bt[0]
        first_ok = (qf == bf or (min(len(qf), len(bf)) >= 4 and (bf.startswith(qf) or qf.startswith(bf)))
                    or SequenceMatcher(None, qf, bf).ratio() >= 0.8)
        left_out = [t for t in bt[1:] if t.isalpha() and t not in qt]
        if not first_ok or (len(qt) >= 2 and left_out and set(qt) <= set(bt)):
            status = "ask"
            best_s = min(best_s, 0.7)

    # Prefix clash: "pan 40" is also the start of "pantop 40".
    first = q.split()[0] if q.split() else ""
    clash = None
    if status == "matched" and len(first) >= 3:
        for sku, med in catalogue.items():
            if sku == best_sku or (exclude and sku in exclude):
                continue
            bf = norm(med["brand"]).split()[0]
            if bf != first and bf.startswith(first) and (_nums(q) & _nums(med["brand"]) or not _nums(q)):
                clash = sku
                break
    if clash:
        status = "ask"
        top = [(best_s, best_sku), (best_s, clash)] + [t for t in top if t[1] not in (best_sku, clash)]
        best_s = min(best_s, 0.5)

    alts = [dict(sku=k, brand=catalogue[k]["brand"], score=round(s, 2)) for s, k in top]
    # What may be shown to a buyer or owner as "did you mean": plausible candidates only, never filler.
    plausible = [a for a in alts if a["score"] >= lo or a["sku"] == best_sku]
    if status == "no_match":
        plausible = []
    return dict(
        query=query, sku=best_sku if status != "no_match" else None,
        brand=catalogue[best_sku]["brand"] if status != "no_match" else None,
        confidence=round(best_s, 2), status=status, via=via,
        alternatives=alts, plausible=plausible,
    )
