"""The order desk pipeline: read, structure, match, decide, reply, guard."""
from pathlib import Path

from . import data as D
from .match import match
from .parse import parse_lines
from .replies import draft
from .rules import allocate, order_checks
from .sie_io import SIE, policy_check

DATA = None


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


def process(order, sie=None, audio_path=None, image_path=None):
    d = get_data()
    sie = sie or SIE(force_offline=True)
    customer = d["customers"][order["customer_id"]]
    rules = d["rules"]
    text, text_source = read_input(order, sie, audio_path, image_path)

    parsed = parse_lines(text)
    learned = D.load_learned(customer["customer_id"])
    line_results = []
    for p in parsed:
        m = match(p["name"], d["catalogue"], rules["match"], sie, learned)
        alloc = None
        if m["status"] == "matched" and p["qty"]:
            alloc = allocate(m["sku"], p["qty"], d["stock"], d["catalogue"], rules)
        line_results.append(dict(query=p["name"], qty=p["qty"], match=m, allocation=alloc,
                                 qty_missing=p["qty"] is None))

    resolved = [dict(sku=l["match"]["sku"], qty=l["qty"]) for l in line_results
                if l["match"]["status"] == "matched" and not l["qty_missing"]]
    blocks, notes, value = order_checks(customer, resolved, d["catalogue"], rules) if resolved else ([], [], 0.0)

    has_ask = any(l["match"]["status"] == "ask" or l["qty_missing"] for l in line_results)
    has_gap = any(l["match"]["status"] == "no_match" or (l["allocation"] and l["allocation"]["status"] != "ok")
                  for l in line_results)
    if blocks:
        decision = "hold"
    elif has_ask:
        decision = "ask"
    elif not resolved:
        decision = "ask"
    elif value > rules["credit"]["needs_approval_if_order_value_gt"]:
        decision = "needs_approval"
    elif has_gap:
        decision = "partial"
    else:
        decision = "accept"

    reply = draft(customer, decision, line_results, blocks)
    problems = policy_check(reply, decision)
    g = sie.guard(reply)
    guard = dict(model_verdict=g["verdict"], model_source=g["source"], unsafe_score=g["unsafe_score"],
                 safe_score=g.get("safe_score"),
                 policy_problems=problems, passed=(g["verdict"] == "safe" and not problems))
    needs_human = decision in ("accept", "partial", "needs_approval")

    reasons = [b["reason"] for b in blocks] + notes
    if needs_human and order["channel"] in ("voice", "photo"):
        what = "photo" if order["channel"] == "photo" else "voice note"
        reasons.append(f"Read from a {what}: check every quantity against the original before approving.")
    reasons += [f"{l['query']}: {l['allocation']['reason']}" for l in line_results
                if l["allocation"] and l["allocation"]["status"] != "ok"]
    reasons += [f"'{l['query']}': the quantity was not clear in the message; asking the buyer, not guessing."
                for l in line_results if l["qty_missing"]]
    reasons += [f"'{l['query']}' matched {l['match']['brand']} at {l['match']['confidence']}, below the "
                f"auto-accept threshold; asking the buyer." for l in line_results if l["match"]["status"] == "ask"]
    reasons += [f"'{l['query']}' not found in the catalogue (best guess scored {l['match']['confidence']}); "
                "not guessed." for l in line_results if l["match"]["status"] == "no_match"]

    return dict(
        order_id=order["order_id"], customer_id=customer["customer_id"], customer=customer["name"],
        language=customer["language"], channel=order["channel"], input_text=text, input_source=text_source,
        lines=line_results, decision=decision, reasons=reasons, order_value=round(value, 2),
        requires_human_approval=needs_human, reply=reply, guard=guard,
        sie_live=sie.live,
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
                    filled=(l["allocation"] or {}).get("filled"))
               for l in result["lines"]],
        reasons=result["reasons"], reply_language=result["language"], reply=result["reply"],
        guard_passed=result["guard"]["passed"],
    )
