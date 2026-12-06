"""JSON API over the order desk pipeline, used by the React UI in web/.

    python -m uvicorn api.server:app --reload --port 8000
(or just `npm run dev` from the project root, which starts this and the UI together)
"""
import json
import tempfile
import uuid
from pathlib import Path
from typing import Optional

from fastapi.responses import HTMLResponse, Response
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from desk import data as D
from desk import fulfil, ledger
from desk import orders as O
from desk import overview as V
from desk import books as B
from desk.digest import digest
from desk.agent import get_data, process, public_json
from desk.dialog import Conversation
from desk.rulebook import rulebook
from desk.replies import payment_thanks, reminder
from desk.sie_io import SIE, policy_check
from desk.voice_cmd import build_order, listen

app = FastAPI(title="Pharma Order Desk API")
d = get_data()
sie = SIE()

# In-memory sessions: enough for a local demo.
RUNS = {}           # run_id -> dict(order, audio, image, result)
CONVERSATIONS = {}  # conv_id -> Conversation


def _customer(cid):
    c = d["customers"][cid]
    return dict(customer_id=cid, name=c["name"], city=c["city"], language=c["language"],
                credit_limit=c["credit_limit"], outstanding=c["outstanding"],
                max_days_overdue=c["max_days_overdue"], licence_expiry=str(c["licence_expiry"]))


def _sample_media(o):
    if o["channel"] == "voice":
        p = D.DATA / "orders" / "audio" / f"{o['order_id']}.m4a"
    elif o["channel"] == "photo":
        p = D.DATA / "orders" / "photos" / f"{o['order_id']}.jpg"
    else:
        return None
    return p if p.exists() else None


def _turns(res):
    return [("buyer", res["input_text"], dict(channel=res["channel"], source=res["input_source"])),
            ("agent", res["reply"], dict(guard=res["guard"]))]


def _run_payload(run_id):
    r = RUNS[run_id]["result"]
    return dict(run_id=run_id, result=r, json=public_json(r))


def _conv_payload(cid):
    c = CONVERSATIONS[cid]
    return dict(conversation_id=cid, open=c.open, result=c.result, json=public_json(c.result),
                turns=[dict(who=w, text=t, meta=m) for w, t, m in c.turns])


@app.get("/api/meta")
def meta():
    learned = D.load_learned()
    orders = []
    for o in d["orders"]:
        orders.append(dict(order_id=o["order_id"], customer_id=o["customer_id"],
                           customer=d["customers"][o["customer_id"]]["name"],
                           channel=o["channel"], language=o["language"],
                           preview=o.get("raw") or o.get("roman") or " / ".join(o.get("chit", [])),
                           note=(o.get("expected") or {}).get("note"),
                           has_media=_sample_media(o) is not None))
    return dict(
        sie=dict(live=sie.live, last_error=sie.last_error),
        customers=[_customer(c) for c in d["customers"]],
        orders=orders,
        learned=[dict(customer_id=cid, customer=d["customers"].get(cid, {}).get("name", cid),
                      short_form=k, sku=v["sku"], brand=d["catalogue"].get(v["sku"], {}).get("brand", v["sku"]),
                      by=v.get("by"), learned_at=v.get("learned_at"))
                 for cid, forms in learned.items() for k, v in forms.items()],
        rules=d["rules"],
        pending_approvals=len(O.list_orders(["needs_check", "on_hold"])),
    )


@app.get("/api/samples/{order_id}/media")
def sample_media(order_id: str):
    o = next((o for o in d["orders"] if o["order_id"] == order_id), None)
    p = _sample_media(o) if o else None
    if not p:
        raise HTTPException(404, "No media for this order")
    return FileResponse(p, media_type="audio/mp4" if p.suffix == ".m4a" else "image/jpeg")


def _build_order(order_id, customer_id, channel, raw, kind):
    if order_id:
        o = next((o for o in d["orders"] if o["order_id"] == order_id), None)
        if not o:
            raise HTTPException(404, f"Unknown sample order {order_id}")
        return o
    if customer_id not in d["customers"]:
        raise HTTPException(400, "Pick a chemist")
    return dict(order_id=kind, customer_id=customer_id, channel=channel or "text",
                language=d["customers"][customer_id]["language"], raw=raw or "")


async def _save_upload(upload: Optional[UploadFile]):
    if not upload:
        return None
    tmp = Path(tempfile.mkdtemp()) / Path(upload.filename or "upload.bin").name
    tmp.write_bytes(await upload.read())
    return tmp


@app.post("/api/process")
async def run_process(order_id: str = Form(""), customer_id: str = Form(""), channel: str = Form("text"),
                      raw: str = Form(""), file: Optional[UploadFile] = File(None)):
    order = _build_order(order_id, customer_id, channel, raw, "CUSTOM")
    path = await _save_upload(file)
    audio = path if order["channel"] == "voice" else None
    image = path if order["channel"] == "photo" else None
    if not order_id and order["channel"] != "text" and not path:
        raise HTTPException(400, "Upload a voice note or photo first")
    run_id = uuid.uuid4().hex[:10]
    result = process(order, sie, audio, image)
    RUNS[run_id] = dict(order=order, audio=audio, image=image, result=result,
                        conv_id=D.save_conversation(None, result, _turns(result)))
    return _run_payload(run_id)


class Learn(BaseModel):
    query: str
    sku: str


@app.post("/api/runs/{run_id}/learn")
def learn(run_id: str, body: Learn):
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "Run expired; process the order again")
    D.learn_alias(run["result"]["customer_id"], body.query, body.sku)
    run["result"] = process(run["order"], sie, run["audio"], run["image"])
    D.save_conversation(run.get("conv_id"), run["result"], _turns(run["result"]))
    return _run_payload(run_id)


@app.post("/api/voice")
async def voice_command(file: Optional[UploadFile] = File(None), typed: str = Form(""), language: str = Form("")):
    """Work out which chemist a spoken order is from. Does not start the order: the screen shows what was
    heard first, and the person can correct the chemist."""
    path = await _save_upload(file)
    if not path and not typed.strip():
        raise HTTPException(400, "Record a voice note or type what you said")
    return listen(sie, path, language or None, typed, d["customers"])


class StartChat(BaseModel):
    order_id: str = ""
    customer_id: str = ""
    raw: str = ""
    source: str = ""   # set when raw was already transcribed from a voice command


@app.post("/api/conversations")
def start_chat(body: StartChat):
    cid = uuid.uuid4().hex[:10]
    if body.source:
        if body.customer_id not in d["customers"]:
            raise HTTPException(400, "Pick a chemist")
        order = build_order(d["customers"], body.customer_id, body.raw)
        CONVERSATIONS[cid] = Conversation(order, sie, pre_read=(body.raw, body.source))
    else:
        order = _build_order(body.order_id, body.customer_id, "text", body.raw, "CHAT")
        CONVERSATIONS[cid] = Conversation(order, sie)
    return _conv_payload(cid)


class Say(BaseModel):
    text: str


@app.post("/api/conversations/{cid}/reply")
def chat_reply(cid: str, body: Say):
    c = CONVERSATIONS.get(cid)
    if not c:
        raise HTTPException(404, "Conversation expired; start again")
    if body.text.strip():
        c.buyer_says(body.text.strip())
    return _conv_payload(cid)


class Enqueue(BaseModel):
    run_id: str = ""
    conversation_id: str = ""


@app.post("/api/approvals")
def enqueue(body: Enqueue):
    if body.run_id and body.run_id in RUNS:
        r = RUNS[body.run_id]["result"]
    elif body.conversation_id and body.conversation_id in CONVERSATIONS:
        r = CONVERSATIONS[body.conversation_id].result
    else:
        raise HTTPException(404, "Nothing to queue; process the order again")
    if not (r["requires_human_approval"] and r["guard"]["passed"]):
        raise HTTPException(400, "This order does not need approval")
    D.queue_for_approval(r)
    return dict(ok=True)


@app.get("/api/approvals")
def approvals():
    out = []
    for oid, cid, dec, value, status, rj, when in D.list_approvals():
        r = json.loads(rj)
        out.append(dict(order_id=oid, customer_id=cid, customer=r["customer"], decision=dec, value=value,
                        status=status, decided_at=when, reply=r["reply"], language=r["language"],
                        channel=r["channel"], reasons=r["reasons"], fulfilment=fulfil.fulfilment(oid),
                        lines=[dict(query=l["query"], qty=l["qty"], brand=l["match"]["brand"],
                                    fulfilment=(l["allocation"] or {}).get("status"),
                                    filled=(l["allocation"] or {}).get("filled")) for l in r["lines"]]))
    return out


class Decide(BaseModel):
    status: str


@app.post("/api/approvals/{order_id}/decision")
def decide(order_id: str, body: Decide):
    if body.status not in ("approved", "rejected"):
        raise HTTPException(400, "status must be approved or rejected")
    try:
        out = fulfil.decide(order_id, body.status, sie)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return dict(ok=True, **out)


# ----------------------------------------------------------------------------- payments and dues
def _guarded(text, kind):
    g = sie.guard(text)
    problems = policy_check(text, "ask", kind=kind)
    return dict(model_verdict=g["verdict"], model_source=g["source"], policy_problems=problems,
                passed=(g["verdict"] == "safe" and not problems))


class Pay(BaseModel):
    customer_id: str
    amount: float
    mode: str = ""
    ref: str = ""
    note: str = ""


@app.post("/api/payments")
def add_payment(body: Pay):
    """The owner confirmed a payment (typed or spoken). Records it and drafts a thank-you."""
    try:
        bal = ledger.record_payment(body.customer_id, body.amount, body.mode, body.ref, body.note)
    except ValueError as e:
        raise HTTPException(400, str(e))
    msg = payment_thanks(d["customers"][body.customer_id], body.amount)
    return dict(balance=bal, message=msg, guard=_guarded(msg, "reminder"))


@app.get("/api/dues")
def dues():
    return dict(rows=ledger.dues(d["customers"]))


@app.get("/api/customers/{customer_id}/ledger")
def customer_ledger(customer_id: str):
    if customer_id not in d["customers"]:
        raise HTTPException(404, "Unknown chemist")
    return dict(balance=ledger.balance(customer_id), payments=ledger.payments(customer_id),
                invoices=ledger.invoices(customer_id))


@app.post("/api/customers/{customer_id}/reminder")
def payment_reminder(customer_id: str):
    if customer_id not in d["customers"]:
        raise HTTPException(404, "Unknown chemist")
    b = ledger.balance(customer_id)
    if b["outstanding"] <= 0:
        raise HTTPException(400, "Nothing is due from this chemist.")
    msg = reminder(d["customers"][customer_id], b["outstanding"], b["overdue_days"])
    return dict(message=msg, guard=_guarded(msg, "reminder"), balance=b)


@app.get("/api/digest")
def get_digest():
    return digest(d["customers"])


@app.delete("/api/ledger")
def reset_ledger():
    ledger.reset()
    return dict(ok=True)


@app.delete("/api/learned")
def forget_all():
    D._learned_path().unlink(missing_ok=True)
    CONVERSATIONS.clear()
    return dict(ok=True)


# ----------------------------------------------------------------------------- history and rulebook
@app.get("/api/history")
def history(customer_id: str = "", decision: str = ""):
    rows = D.list_history(customer_id or None, [x for x in decision.split(",") if x] or None)
    for r in rows:
        r["customer"] = d["customers"].get(r["customer_id"], {}).get("name", r["customer_id"])
    total, by = D.history_counts()
    return dict(total=total, by_decision=by, pending=len(D.list_approvals("pending")), rows=rows)


@app.get("/api/history/{conv_id}")
def history_detail(conv_id: int):
    det = D.get_conversation(conv_id)
    if not det:
        raise HTTPException(404, "No such order")
    return dict(turns=det["turns"], result=det["result"], json=public_json(det["result"]))


@app.get("/api/customers/{customer_id}/profile")
def profile(customer_id: str):
    if customer_id not in d["customers"]:
        raise HTTPException(404, "Unknown chemist")
    last = D.last_order(customer_id)
    return dict(
        customer=_customer(customer_id),
        usual=[dict(sku=sku, brand=d["catalogue"][sku]["brand"], times=n, typical_qty=q, last=when)
               for sku, n, q, when in D.usual_items(customer_id)],
        last_order=None if not last else dict(date=last["date"], items=[
            dict(brand=d["catalogue"][k]["brand"], qty=q) for k, q in last["items"]]),
        learned=[dict(short_form=k, brand=d["catalogue"][v]["brand"]) for k, v in D.load_learned(customer_id).items()],
    )


@app.delete("/api/history")
def clear_history():
    D.clear_history()
    CONVERSATIONS.clear()
    return dict(ok=True)


@app.get("/api/rulebook")
def get_rulebook():
    return dict(rules=rulebook(d["rules"]), thresholds=d["rules"])


# ----------------------------------------------------------------------------- the distributor's order book
def _oerr(e):
    return HTTPException(404 if isinstance(e, KeyError) else 400, str(e).strip("'\""))


@app.get("/api/catalogue")
def catalogue():
    return [dict(sku=k, name=v["brand"], strength=v["strength"], pack=v["pack"], price=v["ptr"],
                 stock=d["stock"].get(k, {}).get("qty") if isinstance(d.get("stock"), dict) else None)
            for k, v in d["catalogue"].items()]


@app.post("/api/orders")
async def new_order(customer_id: str = Form(""), channel: str = Form("text"), raw: str = Form(""),
                    sample_id: str = Form(""), heard_text: str = Form(""), heard_source: str = Form(""),
                    source_label: str = Form(""), file: Optional[UploadFile] = File(None)):
    """Put an order in the book from any input: typed or pasted text, a voice note, a photo, a spoken command,
    or one of the demo samples. Returns the checklist for the owner to confirm."""
    path = await _save_upload(file)
    try:
        if sample_id:
            s = next((o for o in d["orders"] if o["order_id"] == sample_id), None)
            if not s:
                raise HTTPException(404, f"Unknown sample order {sample_id}")
            media = _sample_media(s)
            oid = O.create(s["customer_id"], s["channel"], sample=s, sie=sie, source_label=source_label or f"demo sample {sample_id}",
                           audio=media if s["channel"] == "voice" else None,
                           image=media if s["channel"] == "photo" else None)
        else:
            oid = O.create(customer_id, channel, raw=raw, sie=sie, source_label=source_label,
                           audio=path if channel == "voice" else None, image=path if channel == "photo" else None,
                           pre_read=(heard_text, heard_source or "spoken command") if heard_text.strip() else None)
    except (ValueError, KeyError) as e:
        raise _oerr(e)
    return O.view(oid)


@app.get("/api/orders")
def list_orders(status: str = "", customer_id: str = ""):
    return dict(rows=O.list_orders([x for x in status.split(",") if x] or None, customer_id or None),
                autopilot=O.get_settings())


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    try:
        return O.view(order_id)
    except KeyError as e:
        raise _oerr(e)


class Edit(BaseModel):
    action: str
    key: str = ""
    sku: str = ""
    qty: int = 0


@app.post("/api/orders/{order_id}/edit")
def edit_order(order_id: str, body: Edit):
    try:
        O.edit(order_id, body.action, key=body.key, sku=body.sku, qty=body.qty, sie=sie)
        return O.view(order_id)
    except (ValueError, KeyError) as e:
        raise _oerr(e)


class Confirm(BaseModel):
    override: bool = False


@app.post("/api/orders/{order_id}/confirm")
def confirm_order(order_id: str, body: Confirm = Confirm()):
    try:
        O.confirm(order_id, sie=sie, override=body.override)
        return O.view(order_id)
    except (ValueError, KeyError) as e:
        raise _oerr(e)


@app.post("/api/orders/{order_id}/reject")
def reject_order(order_id: str):
    try:
        O.reject(order_id)
        return O.view(order_id)
    except (ValueError, KeyError) as e:
        raise _oerr(e)


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str):
    try:
        O.cancel(order_id)
        return O.view(order_id)
    except (ValueError, KeyError) as e:
        raise _oerr(e)


@app.delete("/api/orders")
def clear_orders():
    O.clear_orders()
    return dict(ok=True)


class Autopilot(BaseModel):
    on: Optional[bool] = None
    after: Optional[int] = None
    max_value: Optional[float] = None
    reset: bool = False


@app.get("/api/autopilot")
def get_autopilot():
    return O.get_settings()


@app.post("/api/autopilot")
def set_autopilot(body: Autopilot):
    if body.reset:
        O.reset_trust()
    return O.set_settings(body.on, body.after, body.max_value)


@app.get("/api/deliveries")
def get_deliveries():
    return O.deliveries()


@app.get("/api/overview")
def business_overview():
    return V.overview()


@app.get("/api/books/products")
def books_products():
    return B.products()


@app.get("/api/books/stores")
def books_stores():
    return B.customers()


@app.get("/api/books/invoices")
def books_invoices():
    return B.invoices()


@app.get("/api/invoices/{order_id}/print", response_class=HTMLResponse)
def invoice_print(order_id: str):
    try:
        return B.invoice_html(order_id)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\""))


@app.get("/api/export/{kind}.csv")
def export_csv(kind: str):
    try:
        text = B.export_csv(kind)
    except KeyError:
        raise HTTPException(404, f"Nothing to export called {kind}")
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})
