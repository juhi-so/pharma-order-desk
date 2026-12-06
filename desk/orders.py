"""The distributor's order book.

Every order, however it arrived (typed, pasted WhatsApp text, a voice note, a photo of a chit, a spoken command),
becomes one row here. The agent reads it and shows the owner a plain English checklist: the exact medicine
name, its catalogue ID, the units, the store. The owner fixes anything that is wrong and presses Confirm.

Confirming raises the invoice, picks the delivery day and updates the chemist's balance (desk/fulfil.py).

Autopilot (off until the owner switches it on): once a chemist's orders have been confirmed N times in a row
with no edits, a clean order from that chemist is confirmed without asking. Anything unusual still waits:
a rule hold, a line the agent is unsure about, a short or replaced line, a high value, a quantity far above
the chemist's habit, a possible duplicate, a chemist who is overdue or near the credit limit, and anything read
from a voice note or photo.
"""
import json
from datetime import datetime

from . import data as D
from . import fulfil, ledger
from .agent import get_data, process
from .delivery import next_delivery
from .sie_io import SIE

STATUS_LABEL = {"needs_check": "Needs your check", "on_hold": "On hold by a rule", "confirmed": "Confirmed",
                "rejected": "Rejected", "cancelled": "Cancelled"}
DEFAULTS = dict(autopilot="off", autopilot_after="5", autopilot_max_value="15000")


# ----------------------------------------------------------------------------- settings and trust
def get_settings():
    con = D._db()
    rows = dict(con.execute("SELECT key, value FROM settings").fetchall())
    streaks = dict(con.execute("SELECT customer_id, streak FROM trust").fetchall())
    con.close()
    s = {**DEFAULTS, **rows}
    return dict(autopilot=s["autopilot"] == "on", after=int(s["autopilot_after"]),
                max_value=float(s["autopilot_max_value"]), streaks=streaks)


def set_settings(autopilot=None, after=None, max_value=None):
    con = D._db()
    for k, v in (("autopilot", None if autopilot is None else ("on" if autopilot else "off")),
                 ("autopilot_after", None if after is None else str(int(max(1, after)))),
                 ("autopilot_max_value", None if max_value is None else str(float(max(0, max_value))))):
        if v is not None:
            con.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, v))
    con.commit()
    con.close()
    return get_settings()


def _set_streak(customer_id, n):
    con = D._db()
    con.execute("INSERT OR REPLACE INTO trust VALUES (?,?)", (customer_id, max(0, n)))
    con.commit()
    con.close()


def reset_trust():
    con = D._db()
    con.execute("DELETE FROM trust")
    con.commit()
    con.close()


# ----------------------------------------------------------------------------- storage helpers
def _state_dump(st):
    return json.dumps({k: (sorted(v) if isinstance(v, set) else
                           {kk: (sorted(vv) if isinstance(vv, set) else vv) for kk, vv in v.items()} if isinstance(v, dict) else v)
                       for k, v in st.items()}, ensure_ascii=False)


def _state_load(text):
    st = json.loads(text or "{}")
    st["drop"] = set(st.get("drop", []))
    st["exclude"] = {k: set(v) for k, v in st.get("exclude", {}).items()}
    for k in ("resolve", "rename", "qty", "qty_set", "sub"):
        st.setdefault(k, {})
    st.setdefault("extra", [])
    if st.get("pre_read"):
        st["pre_read"] = tuple(st["pre_read"])
    return st


def _next_id():
    con = D._db()
    n = (con.execute("SELECT COALESCE(MAX(seq),0) FROM orders").fetchone()[0] or 0) + 1
    con.close()
    return n, f"ORD-{n:04d}"


def _row(order_id):
    con = D._db()
    r = con.execute("SELECT order_id, seq, customer_id, channel, source_label, input_text, input_source, state_json, "
                    "result_json, status, decision, value, edits, conv_id, created_at, updated_at, confirmed_at, "
                    "confirmed_by, note FROM orders WHERE order_id=?", (order_id,)).fetchone()
    con.close()
    if not r:
        raise KeyError(f"No order {order_id}")
    keys = ["order_id", "seq", "customer_id", "channel", "source_label", "input_text", "input_source", "state_json",
            "result_json", "status", "decision", "value", "edits", "conv_id", "created_at", "updated_at",
            "confirmed_at", "confirmed_by", "note"]
    return dict(zip(keys, r))


def _write(row, result, state):
    con = D._db()
    con.execute("UPDATE orders SET state_json=?, result_json=?, status=?, decision=?, value=?, edits=?, conv_id=?, "
                "updated_at=?, confirmed_at=?, confirmed_by=?, note=? WHERE order_id=?",
                (_state_dump(state), json.dumps(result, ensure_ascii=False), row["status"], result["decision"],
                 result["order_value"], row["edits"], row["conv_id"], D._now(), row["confirmed_at"],
                 row["confirmed_by"], row["note"], row["order_id"]))
    con.commit()
    con.close()


def _log(row, result):
    """Keep the activity log in step (one entry per order, updated on every edit)."""
    turns = [("buyer", result["input_text"], dict(channel=result["channel"], source=result["input_source"])),
             ("agent", result["reply"], dict(guard=result["guard"]))]
    row["conv_id"] = D.save_conversation(row.get("conv_id"), result, turns, False)


# ----------------------------------------------------------------------------- create and edit
def create(customer_id, channel, raw="", audio=None, image=None, sie=None, source_label="", pre_read=None,
           language=None, sample=None):
    """Read an order and put it in the book. Returns the order id."""
    d = get_data()
    if customer_id not in d["customers"]:
        raise ValueError("Pick the chemist this order is from.")
    sie = sie or SIE(force_offline=True)
    seq, oid = _next_id()
    base = dict(sample) if sample else dict(raw=raw)
    order = dict(base, order_id=oid, customer_id=customer_id, channel=channel,
                 language=language or d["customers"][customer_id]["language"])
    if channel == "text" and not order.get("raw", "").strip() and not pre_read:
        raise ValueError("Type or paste the order first.")
    if channel in ("voice", "photo") and not (audio or image or pre_read or sample):
        raise ValueError("Upload the voice note or the photo first.")
    state = _state_load("{}")
    if pre_read:
        state["pre_read"] = tuple(pre_read)
    result = process(order, sie, audio, image, state)
    state["pre_read"] = (result["input_text"], result["input_source"])  # never read the audio or photo twice
    con = D._db()
    con.execute("INSERT INTO orders (order_id, seq, customer_id, channel, source_label, input_text, input_source, "
                "status, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (oid, seq, customer_id, channel, source_label or "", result["input_text"], result["input_source"],
                 "needs_check", D._now()))
    con.commit()
    con.close()
    row = dict(_row(oid))
    row["status"] = "on_hold" if result["decision"] == "hold" else "needs_check"
    _log(row, result)
    _write(row, result, state)
    # Autopilot: only a clean order from a trusted chemist, never from a voice note or photo.
    ok, why = autopilot_ok(row["order_id"], result)
    if ok:
        confirm(oid, sie=sie, who="autopilot")
    return oid


def _rerun(order_id, state, sie, bump=True):
    row = _row(order_id)
    if row["status"] not in ("needs_check", "on_hold"):
        raise ValueError(f"{order_id} is already {STATUS_LABEL.get(row['status'], row['status']).lower()}.")
    d = get_data()
    order = dict(order_id=order_id, customer_id=row["customer_id"], channel=row["channel"],
                 language=d["customers"][row["customer_id"]]["language"], raw=row["input_text"])
    result = process(order, sie or SIE(force_offline=True), None, None, state)
    row["status"] = "on_hold" if result["decision"] == "hold" else "needs_check"
    if bump:
        row["edits"] += 1
    _log(row, result)
    _write(row, result, state)
    return result


def edit(order_id, action, key=None, sku=None, qty=None, sie=None):
    """The owner's corrections. Every action re-reads the order from scratch with the correction applied.

    choose      pick the medicine for an unclear line        (key, sku)     also teaches that short form
    qty         set or fix the quantity of a line            (key, qty)
    remove      leave a line out                             (key)
    add         add a medicine that was not in the message   (sku, qty)
    replace     accept the offered replacement for a line    (key)
    no_replace  decline the offered replacement              (key)
    repeat_yes / repeat_no   answer "same as last time"
    """
    row = _row(order_id)
    st = _state_load(row["state_json"])
    cat = get_data()["catalogue"]
    if action == "choose":
        if sku not in cat:
            raise ValueError("Pick a medicine from the catalogue.")
        st["resolve"][key] = sku
        st["exclude"].pop(key, None)
        D.learn_alias(row["customer_id"], key, sku, by="owner")
    elif action == "qty":
        if not qty or int(qty) <= 0:
            raise ValueError("The quantity must be more than zero.")
        st["qty_set"][key] = int(qty)
    elif action == "remove":
        if key.startswith("added:"):
            st["extra"] = [e for e in st["extra"] if f"added:{e['sku']}" != key]
        st["drop"].add(key)
    elif action == "add":
        if sku not in cat or not qty or int(qty) <= 0:
            raise ValueError("Pick a medicine and a quantity.")
        st["extra"] = [e for e in st["extra"] if e["sku"] != sku] + [dict(sku=sku, qty=int(qty))]
        st["drop"].discard(f"added:{sku}")
    elif action == "replace":
        st["sub"][key] = "yes"
    elif action == "no_replace":
        st["sub"][key] = "no"
    elif action == "repeat_yes":
        st["reorder"] = "yes"
    elif action == "repeat_no":
        st["reorder"] = "no"
    else:
        raise ValueError(f"Unknown action {action}")
    return _rerun(order_id, st, sie)


# ----------------------------------------------------------------------------- the owner's checklist
def lines_view(result, catalogue):
    """One plain row per line, in English, with the exact catalogue name and ID."""
    out = []
    for n, l in enumerate(result["lines"], 1):
        m, a, sb = l["match"], l.get("allocation"), l.get("substitute")
        row = dict(n=n, key=l["key"], written=l["query"] if not str(l["key"]).startswith("added:") else "(added by you)",
                   qty=l["qty"], sku=None, name=None, strength="", pack="", ships=0, unit_price=0.0, value=0.0,
                   confidence=m.get("confidence"), how=m.get("via", ""), status="ok", note="", options=[],
                   replacement=None, removable=True)
        if m["status"] == "matched":
            med = catalogue[m["sku"]]
            row.update(sku=m["sku"], name=med["brand"], strength=med["strength"], pack=med["pack"],
                       unit_price=med["ptr"])
        elif m["status"] == "ask":
            row.update(status="check", note="The agent is not sure which medicine this is. Pick one.",
                       options=[dict(sku=o["sku"], name=o["brand"], score=o["score"]) for o in (m.get("plausible") or [])])
        else:
            row.update(status="not_found", note="Not found in your catalogue. Pick the medicine or remove the line.")
        if l["qty_missing"]:
            row.update(status="missing_qty", note="No quantity was given. Enter it.")
        if m["status"] == "matched" and not l["qty_missing"]:
            if sb and sb.get("answer") == "yes":
                rep = catalogue[sb["sku"]]
                a2 = sb["allocation"]
                row.update(sku=sb["sku"], name=rep["brand"], strength=rep["strength"], pack=rep["pack"],
                           unit_price=rep["ptr"], ships=a2["filled"], status="ok" if a2["status"] == "ok" else "short",
                           note=f"Replacement for {m['brand']}: same salt and strength.")
                if a2["status"] != "ok":
                    row["note"] += f" Only {a2['filled']} in stock."
            elif a:
                row["ships"] = a["filled"]
                if a["status"] == "ok":
                    row["note"] = a["reason"]
                elif a["status"] == "partial":
                    row.update(status="short", note=a["reason"])
                else:
                    row.update(status="cannot_ship", note=a["reason"])
                    if sb and sb.get("answer") is None:
                        row.update(status="replace_offer", replacement=dict(
                            sku=sb["sku"], name=sb["brand"], strength=sb["strength"],
                            pack_differs=sb["pack_differs"], salt=f"{sb['generic']} {sb['strength']}"))
                    elif sb and sb.get("answer") == "no":
                        row["note"] += " Replacement declined."
            row["value"] = round(row["ships"] * row["unit_price"], 2)
        out.append(row)
    return out


def view(order_id, now=None):
    """Everything the screen needs for one order."""
    d = get_data()
    row = _row(order_id)
    result = json.loads(row["result_json"])
    cust = d["customers"][row["customer_id"]]
    lines = lines_view(result, d["catalogue"])
    ro = result.get("reorder")
    open_items = [x for x in lines if x["status"] in ("check", "not_found", "missing_qty", "replace_offer")]
    reorder_open = bool(ro and ro["answer"] is None)
    ships = [x for x in lines if x["ships"]]
    total = round(sum(x["value"] for x in ships), 2)
    bal = ledger.balance(row["customer_id"])
    blocking, can_override = [], False
    if result["decision"] == "hold":
        codes = result.get("hold_codes", [])
        can_override = "licence_expired" not in codes
        blocking = [r for r in result["reasons"][:max(1, len(codes))]]
    ready = not open_items and not reorder_open and bool(ships) and row["status"] in ("needs_check", "on_hold")
    slot = next_delivery(cust["city"], now or datetime.now(), d["rules"]) if ships else None
    fl = fulfil.fulfilment(order_id) if row["status"] == "confirmed" else None
    streak = get_settings()["streaks"].get(row["customer_id"], 0)
    return dict(
        order_id=order_id, status=row["status"], status_label=STATUS_LABEL.get(row["status"], row["status"]),
        decision=result["decision"], customer_id=row["customer_id"], customer=cust["name"], city=cust["city"],
        channel=row["channel"], source_label=row["source_label"], input_text=row["input_text"],
        input_source=row["input_source"], created_at=row["created_at"], confirmed_at=row["confirmed_at"],
        confirmed_by=row["confirmed_by"], edits=row["edits"], lines=lines, total=total, ready=ready,
        open_count=len(open_items) + (1 if reorder_open else 0),
        reorder=(dict(date=ro["date"], items=ro["items"], answer=ro["answer"]) if ro else None),
        reasons=result["reasons"], hold=dict(active=result["decision"] == "hold", can_override=can_override),
        delivery_if_confirmed=(dict(day=slot["label"], date=str(slot["date"]), reason=slot["reason"]) if slot else None),
        balance=dict(outstanding=bal["outstanding"], credit_limit=bal["credit_limit"], headroom=bal["headroom"],
                     overdue_days=bal["overdue_days"]),
        trust=dict(streak=streak, after=get_settings()["after"]),
        chemist_message=dict(text=result["reply"], language=result["language"], guard_passed=result["guard"]["passed"],
                             guard_source=result["guard"]["model_source"]),
        fulfilment=fl, confirmation_text=confirmation_text(order_id, cust, lines, total, fl),
    )


def confirmation_text(order_id, cust, lines, total, fl=None):
    """The final confirmation, in English, exact names and IDs."""
    rows = [f"{x['n']}. {x['name']} [{x['sku']}] x {x['ships']} strips" for x in lines if x["ships"]]
    head = f"Order {order_id} for {cust['name']} ({cust['city']})"
    tail = [f"Total at trade price: Rs {total:,.2f}"]
    if fl:
        tail += [f"Delivery: {fl['delivery_on']}", f"Invoice due: {fl['due_on']}"]
    return "\n".join([head] + rows + tail)


# ----------------------------------------------------------------------------- confirm, reject, cancel
def autopilot_ok(order_id, result=None):
    """(eligible, why not). Used at intake. Strict on purpose."""
    row = _row(order_id)
    result = result or json.loads(row["result_json"])
    s = get_settings()
    if not s["autopilot"]:
        return False, "Autopilot is off."
    streak = s["streaks"].get(row["customer_id"], 0)
    if streak < s["after"]:
        return False, f"Only {streak} of {s['after']} clean confirmations so far."
    if row["channel"] != "text":
        return False, "Voice notes and photos are always checked by you."
    if result["decision"] != "accept":
        return False, f"The agent's recommendation was '{result['decision']}', not a clean accept."
    if result["order_value"] > s["max_value"]:
        return False, "Above your autopilot value limit."
    b = ledger.balance(row["customer_id"])
    if b["overdue_days"] > 0 or (b["outstanding"] + result["order_value"]) > 0.9 * b["credit_limit"]:
        return False, "This chemist is overdue or close to their credit limit."
    if any(l["from_history"] for l in result["lines"]) or any(l.get("substitute") for l in result["lines"]):
        return False, "The order uses history or a replacement."
    return True, ""


def confirm(order_id, sie=None, who="owner", override=False, now=None):
    v = view(order_id, now)
    if v["status"] not in ("needs_check", "on_hold"):
        raise ValueError(f"{order_id} is already {v['status_label'].lower()}.")
    if v["open_count"]:
        raise ValueError("Resolve every line first: pick the medicine, enter the quantity, or remove the line.")
    if not v["lines"] or not any(x["ships"] for x in v["lines"]):
        raise ValueError("Nothing in this order can ship.")
    if v["hold"]["active"]:
        if not v["hold"]["can_override"]:
            raise ValueError("This order is held because the chemist's drug licence has expired. "
                             "Update the licence first; it cannot be overridden here.")
        if not override:
            raise ValueError("This order is on hold by a rule. Confirm again with override to proceed.")
    row = _row(order_id)
    result = json.loads(row["result_json"])
    D.queue_for_approval(result)
    out = fulfil.decide(order_id, "approved", sie, now=now, who=who)
    clean = row["edits"] == 0 and result["decision"] == "accept" and not override
    streak = get_settings()["streaks"].get(row["customer_id"], 0)
    if who == "owner":
        _set_streak(row["customer_id"], streak + 1 if clean else 0)
    con = D._db()
    con.execute("UPDATE orders SET status='confirmed', confirmed_at=?, confirmed_by=?, note=? WHERE order_id=?",
                (D._now(), who, "confirmed over a rule hold" if override and v["hold"]["active"] else "", order_id))
    con.commit()
    con.close()
    return out


def reject(order_id, who="owner"):
    row = _row(order_id)
    if row["status"] not in ("needs_check", "on_hold"):
        raise ValueError(f"{order_id} is already {STATUS_LABEL.get(row['status'], row['status']).lower()}.")
    con = D._db()
    con.execute("UPDATE orders SET status='rejected', confirmed_at=?, confirmed_by=? WHERE order_id=?",
                (D._now(), who, order_id))
    con.commit()
    con.close()
    _set_streak(row["customer_id"], 0)
    return dict(order_id=order_id, status="rejected")


def cancel(order_id, who="owner"):
    row = _row(order_id)
    if row["status"] != "confirmed":
        raise ValueError("Only a confirmed order can be cancelled.")
    fulfil.cancel(order_id, who)
    con = D._db()
    con.execute("UPDATE orders SET status='cancelled', confirmed_by=? WHERE order_id=?", (who, order_id))
    con.commit()
    con.close()
    _set_streak(row["customer_id"], 0)
    return dict(order_id=order_id, status="cancelled")


# ----------------------------------------------------------------------------- lists
def list_orders(status=None, customer_id=None):
    d = get_data()
    con = D._db()
    q = ("SELECT o.order_id, o.customer_id, o.channel, o.status, o.decision, o.value, o.created_at, o.confirmed_by, "
         "o.edits, o.source_label, f.delivery_on, f.invoice_amount FROM orders o "
         "LEFT JOIN fulfilments f ON f.order_id=o.order_id WHERE 1=1")
    args = []
    if status:
        q += f" AND o.status IN ({','.join('?' * len(status))})"
        args += list(status)
    if customer_id:
        q += " AND o.customer_id=?"
        args.append(customer_id)
    rows = con.execute(q + " ORDER BY o.seq DESC", args).fetchall()
    con.close()
    keys = ["order_id", "customer_id", "channel", "status", "decision", "value", "created_at", "confirmed_by", "edits",
            "source_label", "delivery_on", "invoice_amount"]
    out = []
    for r in rows:
        x = dict(zip(keys, r))
        x["customer"] = d["customers"][x["customer_id"]]["name"]
        x["status_label"] = STATUS_LABEL.get(x["status"], x["status"])
        out.append(x)
    return out


def deliveries():
    """Confirmed orders grouped by delivery day."""
    d = get_data()
    con = D._db()
    rows = con.execute("SELECT f.delivery_on, o.order_id, o.customer_id, f.invoice_amount, o.status FROM fulfilments f "
                       "JOIN orders o ON o.order_id=f.order_id WHERE o.status='confirmed' ORDER BY f.delivery_on, o.seq").fetchall()
    con.close()
    days = {}
    for day, oid, cid, amt, st in rows:
        days.setdefault(day, []).append(dict(order_id=oid, customer=d["customers"][cid]["name"], city=d["customers"][cid]["city"],
                                             invoice_amount=amt))
    return [dict(day=k, label=datetime.fromisoformat(k).strftime("%a %d %b"), orders=v) for k, v in days.items()]


def clear_orders():
    """Demo reset: empties the order book, trust counters, ledger and approvals."""
    con = D._db()
    for t in ("orders", "trust", "approvals", "fulfilments", "invoices", "payments"):
        con.execute(f"DELETE FROM {t}")
    con.commit()
    con.close()
