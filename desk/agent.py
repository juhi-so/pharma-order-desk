"""The order desk pipeline: read, structure, match, decide, reply, guard."""
import re
from pathlib import Path

from . import data as D
from . import ledger
from .match import match, norm
from .parse import parse_lines
from .replies import draft
from .rules import allocate, find_substitute, order_checks
from .sie_io import SIE, policy_check

DATA = None

# "same as last time" in the ways chemists write it (Hinglish, Hindi, Marathi)
REORDER = re.compile(r"pichl[ie]\s*baar|pichla\s*order|pehle\s*jaisa|jaisa\s*pehle|last\s*time|same\s*as\s*(before|last)|"
                     r"usual\s*order|regular\s*order|पिछली\s*बार|पहले\s*जैसा|मागच्या\s*वेळ|मागील\s*ऑर्डर|नेहमीचा|नेहमीसारखा",
                     re.I)


_REPEAT_FILLER = re.compile(r"(?<![\wऀ-ॿ])(jaisa|jaise|wahi|wohi|hi|order|bhej|bhejo|bhejna|do|dena|de|karo|kar|please|pls|"
                            r"सारखा|सारखे|सारखी|जैसा|जैसे|वही|पाठवा|द्या|ऑर्डर|भेजो|दो|दे|ही)(?![\wऀ-ॿ])", re.I)


def _strip_repeat_phrase(text):
    return _REPEAT_FILLER.sub(" ", REORDER.sub(" ", text))


def get_data():
    global DATA
    if DATA is None:
        DATA = D.load()
    return DATA


def read_input(order, sie, audio_path=None, image_path=None):
    """Return (text, source). Falls back to the written fixture when SIE is offline."""
    ch = order["channel"]
    if ch == "text":
        return order["raw"], "text"
    if ch == "voice":
        audio = audio_path or D.DATA / "orders" / "audio" / f"{order['order_id']}.m4a"
        lang = {"Marathi": "mr", "Hinglish": "hi"}.get(order.get("language"))
        text, src = sie.transcribe(audio, lang)
        if text:
            return text, f"transcribed ({src})"
        return order.get("roman") or order.get("raw", ""), "fixture transcript (offline)"
    audio = image_path or D.DATA / "orders" / "photos" / f"{order['order_id']}.jpg"
    text, src = sie.ocr(audio)
    if text:
        return text, f"OCR ({src})"
    return "\n".join(order.get("chit", [])), "fixture chit text (offline)"


def process(order, sie=None, audio_path=None, image_path=None, state=None):
    """state carries what the buyer said in a conversation (see desk/dialog.py):
    pre_read=(text, source), resolve{key:sku}, exclude{key:{sku}}, rename{key:name}, qty{key:int}, drop{key}."""
    state = state or {}
    d = get_data()
    sie = sie or SIE(force_offline=True)
    # live balance: starting balance + approved invoices - recorded payments (unchanged until the owner records any)
    customer = ledger.live_customer(d["customers"][order["customer_id"]])
    rules = d["rules"]
    if state.get("pre_read"):
        text, text_source = state["pre_read"]
    else:
        text, text_source = read_input(order, sie, audio_path, image_path)

    asks_repeat = bool(REORDER.search(text))
    # take the "same as last time" phrase (and its filler words) out before reading medicine lines
    parsed = parse_lines(_strip_repeat_phrase(text) if asks_repeat else text)
    learned = D.load_learned(customer["customer_id"])

    # "Same as last time": the agent proposes the last order from history and asks. It never repeats
    # an order the buyer did not confirm.
    reorder = None
    last = D.last_order(customer["customer_id"]) if asks_repeat else None
    if last and state.get("reorder") != "no":
        reorder = dict(date=last["date"], answer=state.get("reorder"),
                       items=[dict(sku=k, brand=d["catalogue"][k]["brand"], qty=q) for k, q in last["items"]
                              if k in d["catalogue"]])
        for it in reorder["items"]:
            parsed.append(dict(text="(last order)", name=f"last:{it['sku']}", qty=it["qty"], history_sku=it["sku"]))
    # lines the owner added by hand (medicine and quantity picked from the catalogue)
    for ex in state.get("extra", []):
        if ex["sku"] in d["catalogue"]:
            parsed.append(dict(text="(added by you)", name=f"added:{ex['sku']}", qty=int(ex["qty"]),
                               history_sku=ex["sku"], via="added by owner"))
    reorder_open = bool(reorder and reorder["answer"] is None)
    line_results = []
    for p in parsed:
        key = p["name"]
        if key in state.get("drop", ()):
            continue
        if p.get("history_sku"):  # a line taken from the buyer's own last order, not from the message
            sku = p["history_sku"]
            m = dict(query=d["catalogue"][sku]["brand"], sku=sku, brand=d["catalogue"][sku]["brand"],
                     confidence=1.0, status="matched", via=p.get("via", "last order"), alternatives=[], plausible=[])
            name, qty = m["brand"], state.get("qty_set", {}).get(key, p["qty"])
        else:
            name = state.get("rename", {}).get(key, key)
            lm = dict(learned or {})
            if key in state.get("resolve", {}):
                lm[norm(name)] = state["resolve"][key]
            qty = state.get("qty_set", {}).get(key)  # the owner typed a quantity: it wins
            if qty is None:
                qty = p["qty"] if p["qty"] is not None else state.get("qty", {}).get(key)
            m = match(name, d["catalogue"], rules["match"], sie, lm, exclude=state.get("exclude", {}).get(key))
        alloc = None
        if m["status"] == "matched" and qty:
            alloc = allocate(m["sku"], qty, d["stock"], d["catalogue"], rules)
        # A line that cannot ship may get a replacement OFFER (same salt, strength and schedule).
        sub = None
        if alloc and alloc["status"] in ("held_expiry", "out_of_stock") and not reorder_open:
            cand = find_substitute(m["sku"], qty, d["stock"], d["catalogue"], rules)
            if cand:
                sub = dict(cand, answer=state.get("sub", {}).get(key))
        line_results.append(dict(query=name, key=key, qty=qty, match=m, allocation=alloc, substitute=sub,
                                 from_history=p.get("via", "last order") == "last order" and bool(p.get("history_sku")),
                                 qty_missing=qty is None))

    resolved = []
    for l in line_results:
        if l["match"]["status"] == "matched" and not l["qty_missing"]:
            s_ = l["substitute"]
            resolved.append(dict(sku=s_["sku"] if s_ and s_["answer"] == "yes" else l["match"]["sku"], qty=l["qty"]))
    blocks, notes, value = order_checks(customer, resolved, d["catalogue"], rules) if resolved else ([], [], 0.0)

    # Things the owner should look at twice, found by comparing with what this chemist normally does.
    unusual, duplicate = [], None
    for l in line_results:
        if l["match"]["status"] == "matched" and l["qty"]:
            top_before, n_before = D.usual_quantity(customer["customer_id"], l["match"]["sku"])
            if n_before >= 3 and l["qty"] > 4 * top_before and l["qty"] - top_before >= 20:
                unusual.append(f"{l['match']['brand']}: {l['qty']} strips is far above this chemist's usual "
                               f"(never more than {top_before} in {n_before} past orders). Check for a typo before approving.")
    if resolved:
        duplicate = D.find_duplicate(customer["customer_id"], sorted((r_["sku"], r_["qty"]) for r_ in resolved),
                                     order["order_id"])
    if duplicate:
        unusual.append(f"Same lines as {duplicate['order_id']}, which is {duplicate['status']}, entered "
                       f"{duplicate['hours']} hours ago. Possible duplicate.")

    has_ask = (any(l["match"]["status"] == "ask" or l["qty_missing"] for l in line_results) or reorder_open
               or any(l["substitute"] and l["substitute"]["answer"] is None for l in line_results))

    def _gap(l):
        sb = l["substitute"]
        if sb and sb["answer"] == "yes":  # the replacement stands in for the line
            return sb["allocation"]["status"] != "ok"
        return l["match"]["status"] == "no_match" or bool(l["allocation"] and l["allocation"]["status"] != "ok")
    has_gap = any(_gap(l) for l in line_results)
    if blocks:
        decision = "hold"
    elif has_ask:
        decision = "ask"
    elif not resolved:
        decision = "ask"
    elif value > rules["credit"]["needs_approval_if_order_value_gt"] or unusual:
        decision = "needs_approval"
    elif has_gap:
        decision = "partial"
    else:
        decision = "accept"

    reply = draft(customer, decision, line_results, blocks, reorder)
    problems = policy_check(reply, decision)
    g = sie.guard(reply)
    guard = dict(model_verdict=g["verdict"], model_source=g["source"], unsafe_score=g["unsafe_score"],
                 safe_score=g.get("safe_score"),
                 policy_problems=problems, passed=(g["verdict"] == "safe" and not problems))
    needs_human = decision in ("accept", "partial", "needs_approval")

    reasons = [b["reason"] for b in blocks] + notes + (unusual if decision != "hold" else [])
    if needs_human and order["channel"] in ("voice", "photo"):
        what = "photo" if order["channel"] == "photo" else "voice note"
        reasons.append(f"Read from a {what}: check every quantity against the original before approving.")
    reasons += [f"{l['query']}: {l['allocation']['reason']}" for l in line_results
                if l["allocation"] and l["allocation"]["status"] != "ok"]
    reasons += [f"'{l['query']}': the quantity was not clear in the message; asking the buyer, not guessing."
                for l in line_results if l["qty_missing"]]
    for l in line_results:
        if l["match"]["status"] != "ask":
            continue
        reasons.append(f"'{l['query']}' matched {l['match']['brand']} at {l['match']['confidence']}, below the "
                       f"auto-accept threshold; asking the buyer.")
        # Past orders are context for the owner. They never make the agent skip the question.
        for a in (l["match"].get("plausible") or [])[:2]:
            n, when = D.times_ordered(customer["customer_id"], a["sku"])
            if n:
                reasons.append(f"History: {customer['name']} has ordered {a['brand']} {n} time{'s' if n > 1 else ''} "
                               f"before (last on {when}).")
    for l in line_results:
        sb = l["substitute"]
        if not sb:
            continue
        same = f"{sb['generic']} {sb['strength']}, same schedule"
        pack = " (pack size differs, check before approving)" if sb["pack_differs"] else ""
        if sb["answer"] is None:
            reasons.append(f"{l['match']['brand']} cannot ship. Offered {sb['brand']} instead ({same}){pack}. "
                           "Needs the buyer's yes and the owner's approval; never substituted silently.")
        elif sb["answer"] == "yes":
            reasons.append(f"Buyer accepted {sb['brand']} in place of {l['match']['brand']} ({same}){pack}. "
                           "Substitution needs the owner's approval.")
        else:
            reasons.append(f"Buyer declined {sb['brand']} in place of {l['match']['brand']}.")
    if reorder:
        n_ = len(reorder["items"])
        if reorder["answer"] is None:
            reasons.append(f"The buyer asked for 'same as last time'. Showing the {n_} lines of the order from "
                           f"{reorder['date']} and asking first: history is never repeated unconfirmed.")
        else:
            reasons.append(f"Repeated the order from {reorder['date']} ({n_} lines) after the buyer confirmed it.")
    reasons += [f"'{l['query']}' not found in the catalogue (best guess scored {l['match']['confidence']}); "
                "not guessed." for l in line_results if l["match"]["status"] == "no_match"]

    return dict(
        order_id=order["order_id"], customer_id=customer["customer_id"], customer=customer["name"],
        language=customer["language"], channel=order["channel"], input_text=text, input_source=text_source,
        lines=line_results, decision=decision, reasons=reasons, order_value=round(value, 2),
        requires_human_approval=needs_human, reply=reply, guard=guard,
        sie_live=sie.live, reorder=reorder, hold_codes=[b["code"] for b in blocks],
    )


def public_json(result):
    """The structured JSON the problem statement asks for, alongside the message."""
    return dict(
        order_id=result["order_id"], customer_id=result["customer_id"], decision=result["decision"],
        requires_human_approval=result["requires_human_approval"], order_value=result["order_value"],
        lines=[dict(query=l["query"], qty=l["qty"], sku=l["match"]["sku"], brand=l["match"]["brand"],
                    match_confidence=l["match"]["confidence"], match_status=l["match"]["status"],
                    qty_missing=l.get("qty_missing", False),
                    fulfilment=(l["allocation"] or {}).get("status"),
                    filled=(l["allocation"] or {}).get("filled"),
                    substitute=(None if not l.get("substitute") else dict(
                        sku=l["substitute"]["sku"], brand=l["substitute"]["brand"], answer=l["substitute"]["answer"])))
               for l in result["lines"]],
        reasons=result["reasons"], reply_language=result["language"], reply=result["reply"],
        guard_passed=result["guard"]["passed"],
    )
