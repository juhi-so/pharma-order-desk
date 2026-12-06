"""Streamlit demo: a WhatsApp-style order desk with an owner approval queue.

    streamlit run app.py
"""
import json
import tempfile
from pathlib import Path

import streamlit as st

from desk import data as D
from desk import fulfil, ledger
from desk.digest import digest
from desk.replies import payment_thanks, reminder
from desk.agent import get_data, process, public_json
from desk.dialog import Conversation
from desk.sie_io import SIE, policy_check
from desk.voice_cmd import build_order, listen

st.set_page_config(page_title="Pharma Order Desk", page_icon="💊", layout="wide")

d = get_data()
sie = SIE()
BADGE = {"accept": "🟢 Accept", "partial": "🟡 Partly fill", "ask": "🔵 Ask the buyer",
         "hold": "🔴 Hold (rule)", "needs_approval": "🟠 Priority review"}

st.title("💊 Pharma Order Desk")
st.caption("WhatsApp orders in Hinglish and Marathi → structured, credit-checked, ready for the owner to approve.")
with st.sidebar:
    st.subheader("Models")
    st.write("SIE live" if sie.live else "SIE offline (local fallback, key not set)")
    if sie.last_error:
        st.warning(sie.last_error)
    st.caption("Every SIE call is labelled 'sie' or 'offline' in the input source line.")
    st.divider()
    learned_all = D.load_learned()
    n_learned = sum(len(v) for v in learned_all.values())
    st.write(f"Remembered short forms: **{n_learned}**")
    if n_learned and st.button("Forget them all (demo reset)"):
        D._learned_path().unlink(missing_ok=True)
        st.session_state.pop("conv", None)
        st.rerun()

def _owner_turns(res):
    return [("buyer", res["input_text"], dict(channel=res["channel"], source=res["input_source"])),
            ("agent", res["reply"], dict(guard=res["guard"]))]


tab_chat, tab_desk, tab_queue, tab_dues, tab_hist = st.tabs(
    ["Chat with the buyer", "Order desk (owner view)", "Approval queue", "Payments & dues", "History"])

with tab_chat:
    st.caption("The agent asks the buyer when it is not sure. Answer as the buyer: haan / nahi, a number, "
               "or the right name. A confirmed short form is remembered for that chemist.")
    pick, chat = st.columns([2, 5])
    with pick:
        src = st.radio("Start from", ["Sample order", "Type a message", "Voice command"], key="chat_src")
        voice_pre = None
        if src == "Sample order":
            cids = [o["order_id"] for o in d["orders"]]
            coid = st.selectbox("Sample", cids, key="chat_oid", format_func=lambda i: next(
                f"{i} · {o['channel']} · {o['language']} · {d['customers'][o['customer_id']]['name']}"
                for o in d["orders"] if o["order_id"] == i))
            corder = next(o for o in d["orders"] if o["order_id"] == coid)
        elif src == "Type a message":
            ccid = st.selectbox("Chemist", list(d["customers"]), key="chat_cid",
                                format_func=lambda c: f"{c} · {d['customers'][c]['name']}")
            corder = dict(order_id="CHAT", customer_id=ccid, channel="text", language=d["customers"][ccid]["language"],
                          raw=st.text_area("Message", "Pan 40 chahiye 10 strip aur Dolo 650 ke 20 patte", key="chat_raw"))
        else:
            st.caption("Say who the order is from, then the order. For example: "
                       "“Apna Chemist ka order hai. Dolo 650 ke bees patte aur Pantop 40 ke das patte.” "
                       "Marathi works too: “हा ऑर्डर गजानन मेडिकल्स कडून आला आहे …”. "
                       "You can also say a payment (“Apna Chemist ne bees hazaar UPI se diye”) or ask “Om Chemist ka kitna baaki hai”. "
                       "Voice never approves an order; approval stays a button.")
            lang = st.selectbox("Language spoken", ["Auto-detect", "Hindi / Hinglish", "Marathi"], key="v_lang")
            rec = st.audio_input("Record", key="v_rec")
            up = st.file_uploader("…or upload a voice note", type=["wav", "mp3", "m4a", "ogg", "mp4"], key="v_up")
            typed = st.text_input("…or type what you said (works without SIE)", key="v_typed")
            if st.button("Listen", key="v_go"):
                audio = rec or up
                path = None
                if audio is not None and not typed.strip():
                    name = getattr(audio, "name", "") or "voice.wav"
                    path = Path(tempfile.mkdtemp()) / (name if "." in name else name + ".wav")
                    path.write_bytes(audio.getvalue())
                code = {"Hindi / Hinglish": "hi", "Marathi": "mr"}.get(lang)
                st.session_state["voice"] = listen(sie, path, code, typed, d["customers"])
                st.session_state.pop("conv", None)
            v = st.session_state.get("voice")
            corder = None
            if v:
                st.markdown("**Heard:** " + (v["transcript"] or "nothing"))
                st.caption(v["source"])
                if v["status"] == "refused":
                    st.warning(v["note"])
                else:
                    opts = list(d["customers"])
                    default = (v["customer"] or (v["alternatives"][0] if v["alternatives"] else {})).get("customer_id")
                    if v["status"] == "matched":
                        st.success(f"Chemist: {v['customer']['name']} (confidence {v['customer']['confidence']:.2f})")
                    else:
                        st.warning(v["note"])
                    cid = st.selectbox("Chemist", opts, index=opts.index(default) if default in opts else 0,
                                       key=f"v_cid_{v['transcript']}",
                                       format_func=lambda c: f"{c} · {d['customers'][c]['name']}")
                    if v["intent"] == "payment":
                        st.info("This is a payment received, not an order. Check the amount, then record it.")
                        amt = st.number_input("Amount (₹)", min_value=0.0, step=1000.0, key=f"v_amt_{v['transcript']}",
                                              value=float((v["payment"] or {}).get("amount") or 0))
                        modes = ["", "UPI", "Cash", "Cheque", "Bank transfer"]
                        md = (v["payment"] or {}).get("mode", "")
                        mode_ = st.selectbox("Paid by", modes, index=modes.index(md) if md in modes else 0,
                                             key=f"v_mode_{v['transcript']}", format_func=lambda m: m or "Not said")
                        if st.button("Record payment", type="primary", key="v_pay"):
                            try:
                                out = ledger.record_payment(cid, amt, mode_, note="recorded by voice command")
                                st.success(f"Recorded ₹{amt:,.0f}. {out['name']} now owes ₹{out['outstanding']:,.0f}"
                                           + (" and the overdue balance is cleared." if out["overdue_cleared"] else "."))
                            except ValueError as e:
                                st.error(str(e))
                    elif v["intent"] == "balance":
                        b_ = ledger.balance(cid, d["customers"])
                        st.success(f"{b_['name']} owes ₹{b_['outstanding']:,.0f} of a ₹{b_['credit_limit']:,.0f} limit "
                                   f"(₹{b_['headroom']:,.0f} room left)"
                                   + (f", {b_['overdue_days']} days overdue." if b_["overdue_days"] else ", nothing overdue."))
                    else:
                        body = st.text_area("Order text", v["body"], key=f"v_body_{v['transcript']}")
                        if body.strip():
                            corder = build_order(d["customers"], cid, body.strip())
                            voice_pre = (body.strip(), f"voice command ({v['source']})")
        if st.button("Start conversation", type="primary", key="chat_start", disabled=corder is None):
            st.session_state["conv"] = Conversation(corder, sie, pre_read=voice_pre)
            st.rerun()
    with chat:
        conv = st.session_state.get("conv")
        if conv is None:
            st.info("Pick an order and start the conversation.")
        else:
            for who, text, meta in conv.turns:
                with st.chat_message("user" if who == "buyer" else "assistant"):
                    if who == "buyer":
                        ch = meta.get("channel")
                        if ch in ("voice", "photo"):
                            st.caption(("🎤 Voice note, transcribed" if ch == "voice" else "📷 Photo of the chit, read by OCR")
                                       + f" · {meta['source']}")
                        st.text(text)
                    else:
                        g = meta.get("guard")
                        if g and not g["passed"]:
                            st.error("⛔ The guard blocked this message, so it was not sent.")
                            with st.expander("Blocked text"):
                                st.text(text)
                        else:
                            st.text(text)
                            if g:
                                st.caption("✅ guard passed" + (f" · {g['model_source']}" if g["model_source"] else ""))
            if conv.open:
                st.caption("Waiting for the buyer's answer.")
                answer = st.chat_input("Reply as the buyer…", key="chat_in")
                if answer:
                    conv.buyer_says(answer)
                    st.rerun()
            else:
                r = conv.result
                st.divider()
                st.subheader(BADGE[r["decision"]])
                for why in r["reasons"] or ["All lines matched with high confidence and every rule passed."]:
                    st.write("• " + why)
                if r["requires_human_approval"] and r["guard"]["passed"]:
                    if st.button("Send to owner for approval", key="chat_approve"):
                        D.queue_for_approval(r)
                        st.success("Queued in the Approval queue. Nothing is confirmed to the buyer until the owner approves.")
                with st.expander("Structured JSON"):
                    st.json(public_json(r))

with tab_desk:
    left, right = st.columns([2, 3])
    with left:
        mode = st.radio("Order source", ["Sample order", "Type or upload my own"], horizontal=True)
        audio_path = image_path = None
        if mode == "Sample order":
            ids = [o["order_id"] for o in d["orders"]]
            oid = st.selectbox("Sample", ids, format_func=lambda i: next(
                f"{i} · {o['channel']} · {o['language']} · {d['customers'][o['customer_id']]['name']}"
                for o in d["orders"] if o["order_id"] == i))
            order = next(o for o in d["orders"] if o["order_id"] == oid)
        else:
            cid = st.selectbox("Chemist", list(d["customers"]), format_func=lambda c: f"{c} · {d['customers'][c]['name']}")
            channel = st.radio("Channel", ["text", "voice", "photo"], horizontal=True)
            order = dict(order_id="CUSTOM", customer_id=cid, channel=channel,
                         language=d["customers"][cid]["language"])
            if channel == "text":
                order["raw"] = st.text_area("Message", "Dolo 650 ke 20 patte aur Cetzine 10 patte bhejna")
            else:
                up = st.file_uploader("Voice note" if channel == "voice" else "Photo of the chit",
                                      type=["m4a", "mp3", "wav", "ogg"] if channel == "voice" else ["jpg", "jpeg", "png"])
                if up:
                    tmp = Path(tempfile.mkdtemp()) / up.name
                    tmp.write_bytes(up.getvalue())
                    audio_path, image_path = (tmp, None) if channel == "voice" else (None, tmp)
                    if channel == "photo":
                        st.image(up.getvalue(), width=300)
        run = st.button("Process order", type="primary")

    with right:
        if run:
            res = process(order, sie, audio_path, image_path)
            st.session_state["owner_conv"] = D.save_conversation(None, res, _owner_turns(res))
            st.session_state["res"] = res
            st.session_state["args"] = (order, audio_path, image_path)
        res = st.session_state.get("res")
        if res:
            st.subheader(BADGE[res["decision"]])
            st.caption(f"{res['customer']} · {res['channel']} · {res['language']} · input: {res['input_source']}")
            learned = [l for l in res["lines"] if l["match"].get("via") == "learned short form"]
            if learned:
                st.success("Used remembered short forms: " + ", ".join(
                    f"'{l['query']}' = {l['match']['brand']}" for l in learned))
            st.markdown("**What came in**")
            st.code(res["input_text"], language=None)
            st.markdown("**Structured lines**")
            st.dataframe([dict(
                said=l["query"], qty=l["qty"], matched_to=l["match"]["brand"] or "-",
                confidence=l["match"]["confidence"], match=l["match"]["status"],
                fulfilment=(l["allocation"] or {}).get("status", "-"),
                filled=str((l["allocation"] or {}).get("filled", "-"))) for l in res["lines"]],
                width="stretch", hide_index=True)
            asks = [l for l in res["lines"] if l["match"]["status"] == "ask"]
            if asks:
                st.markdown("**Owner: confirm what the buyer meant**")
                st.caption("Your choice is remembered for this chemist, so the agent will not ask again.")
            for i, l in enumerate(asks):
                opts = (l["match"].get("plausible") or l["match"]["alternatives"][:1])[:3]
                cols = st.columns(len(opts) + 1)
                cols[0].write(f"'{l['query']}' means:")
                for j, alt in enumerate(opts):
                    if cols[j + 1].button(alt["brand"], key=f"learn{i}{j}{alt['sku']}"):
                        D.learn_alias(res["customer_id"], l["query"], alt["sku"])
                        o, a, im = st.session_state["args"]
                        st.session_state["res"] = process(o, sie, a, im)
                        D.save_conversation(st.session_state.get("owner_conv"), st.session_state["res"],
                                            _owner_turns(st.session_state["res"]))
                        st.rerun()
            st.markdown("**Why**")
            for r in res["reasons"] or ["All lines matched with high confidence and every rule passed."]:
                st.write("• " + r)
            st.markdown(f"**Reply to buyer ({res['language']})**")
            st.code(res["reply"], language=None)
            g = res["guard"]
            st.write(("✅ Guard passed" if g["passed"] else "⛔ Guard blocked this message")
                     + f" · model: {g['model_verdict']} ({g['model_source']})"
                     + (f" · policy: {', '.join(g['policy_problems'])}" if g["policy_problems"] else ""))
            if res["requires_human_approval"] and g["passed"]:
                if st.button("Send to owner for approval"):
                    D.queue_for_approval(res)
                    st.success("Queued. Nothing is confirmed to the buyer until the owner approves.")
            elif res["decision"] in ("hold", "ask") and g["passed"]:
                st.info("This reply can go out now: it does not commit any money.")
            with st.expander("Structured JSON"):
                st.json(public_json(res))

with tab_queue:
    g_ = digest(d["customers"])
    with st.expander("Today at a glance", expanded=bool(g_["attention"] or g_["deliveries"])):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Needs your attention**")
            for a in g_["attention"] or []:
                st.write(f"• **{a['name']}**: owes ₹{a['outstanding']:,.0f}"
                         + (f", {a['overdue_days']} days overdue" if a["overdue_days"] else "") + f". {a['action']}")
            if g_["unclear_names"]:
                st.markdown("**Names the agent keeps asking about**")
                for u in g_["unclear_names"]:
                    st.write(f"• “{u['name']}” ({u['times']}×)")
        with c2:
            st.markdown("**Deliveries scheduled**")
            for x in g_["deliveries"]:
                st.write(f"• **{x['day']}**: " + ", ".join(o["customer"] for o in x["orders"]))
            if not g_["deliveries"]:
                st.write("None yet. Approve an order to schedule one.")
            st.caption(f"Invoiced ₹{g_['invoiced']:,.0f} · payments recorded ₹{g_['received']:,.0f}")
    rows = D.list_approvals()
    if not rows:
        st.info("Nothing waiting. Process an order and send it for approval.")
    for oid, cid, dec, value, status, rj, when in rows:
        r = json.loads(rj)
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1, 2])
            c1.markdown(f"**{oid}** · {r['customer']} · {BADGE.get(dec, dec)}")
            c2.write(f"₹{value:,.0f}")
            c3.write(f"Status: **{status}**" + (f" at {when}" if when else ""))
            st.code(r["reply"], language=None)
            fl = fulfil.fulfilment(oid)
            if fl:
                st.markdown(f"**Delivery:** {fl['delivery_on']} · **Invoice:** ₹{fl['invoice_amount']:,.0f} for what ships, "
                            f"due {fl['due_on']}")
                st.caption(fl["delivery_reason"])
                st.markdown("**Confirmation to the chemist**")
                st.code(fl["message"], language=None)
                st.caption("✅ guard passed" if fl["guard"]["passed"] else "⛔ guard blocked this message, do not send")
            if status == "pending":
                a, b = st.columns(2)
                if a.button("Approve", key=f"a{oid}", type="primary"):
                    fulfil.decide(oid, "approved", sie)
                    st.rerun()
                if b.button("Reject", key=f"r{oid}"):
                    fulfil.decide(oid, "rejected", sie)
                    st.rerun()

with tab_dues:
    st.caption("Who owes what. Recording a payment lowers the balance; paying off an old overdue balance lifts the hold on "
               "the chemist's next order. Nothing here moves real money: it records what you confirm.")
    rows = ledger.dues(d["customers"])
    cl, cr = st.columns([2, 3])
    with cl:
        st.subheader("Record a payment")
        pcid = st.selectbox("Chemist", [r["customer_id"] for r in rows], key="pay_cid",
                            format_func=lambda c: f"{c} · {d['customers'][c]['name']}")
        pamt = st.number_input("Amount (₹)", min_value=0.0, step=1000.0, key="pay_amt")
        pmode = st.selectbox("Paid by", ["UPI", "Cash", "Cheque", "Bank transfer"], key="pay_mode")
        pnote = st.text_input("Note (optional)", key="pay_note")
        if st.button("Record payment", type="primary", key="pay_go"):
            try:
                out = ledger.record_payment(pcid, pamt, pmode, note=pnote)
                st.session_state["pay_msg"] = (f"Recorded ₹{pamt:,.0f}. {out['name']} now owes ₹{out['outstanding']:,.0f}.",
                                               payment_thanks(d["customers"][pcid], pamt))
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if st.session_state.get("pay_msg"):
            st.success(st.session_state["pay_msg"][0])
            st.caption("Thank-you message (copy it to WhatsApp):")
            st.code(st.session_state["pay_msg"][1], language=None)
        if st.button("Reset demo payments and invoices", key="pay_reset"):
            ledger.reset()
            st.session_state.pop("pay_msg", None)
            st.rerun()
    with cr:
        st.subheader("Who owes what")
        for r in rows:
            with st.container(border=True):
                a, b, c3 = st.columns([3, 2, 2])
                a.markdown(f"**{r['name']}**  \n{r['action']}")
                b.write(f"₹{r['outstanding']:,.0f} of ₹{r['credit_limit']:,.0f} ({r['used_pct']}%)")
                c3.write(f"{r['overdue_days']} days overdue" if r["overdue_days"]
                         else ("overdue cleared" if r["overdue_cleared"] else "on time"))
                if r["outstanding"] > 0 and st.button("Draft a reminder", key=f"rem_{r['customer_id']}"):
                    msg = reminder(d["customers"][r["customer_id"]], r["outstanding"], r["overdue_days"])
                    st.code(msg, language=None)
                    ok_ = not policy_check(msg, "ask", kind="reminder") and sie.guard(msg)["verdict"] == "safe"
                    st.caption("✅ guard passed. Copy it to WhatsApp; the app does not send it." if ok_ else "⛔ guard blocked this message")

with tab_hist:
    total, by_dec = D.history_counts()
    pending = len(D.list_approvals("pending"))
    m = st.columns(4)
    m[0].metric("Orders handled", total)
    m[1].metric("Waiting for owner", pending)
    m[2].metric("Held by a rule", by_dec.get("hold", 0))
    m[3].metric("Asked the buyer", by_dec.get("ask", 0))

    f1, f2 = st.columns([2, 3])
    who = f1.selectbox("Chemist", ["All"] + list(d["customers"]), key="h_who",
                       format_func=lambda c: c if c == "All" else f"{c} · {d['customers'][c]['name']}")
    decs = f2.multiselect("Decision", list(BADGE), key="h_dec", format_func=lambda x: BADGE[x])
    rows = D.list_history(None if who == "All" else who, decs or None)

    if who != "All":
        c = d["customers"][who]
        with st.container(border=True):
            st.markdown(f"**{c['name']}** · {c['city']} · {c['language']}")
            k = st.columns(3)
            k[0].metric("Outstanding", f"₹{c['outstanding']:,.0f}", f"limit ₹{c['credit_limit']:,.0f}", delta_color="off")
            k[1].metric("Longest overdue", f"{c['max_days_overdue']} days")
            k[2].metric("Licence valid until", str(c["licence_expiry"]))
            st.markdown("**What they usually order**")
            ui = D.usual_items(who)
            st.dataframe([dict(medicine=d["catalogue"][sku]["brand"], times_ordered=n, typical_qty=q, last_ordered=last)
                          for sku, n, q, last in ui], hide_index=True, width="stretch")
            learned = D.load_learned(who)
            if learned:
                st.markdown("**Short forms the agent remembers**")
                for form, sku in learned.items():
                    a, b = st.columns([4, 1])
                    a.write(f"'{form}' = {d['catalogue'][sku]['brand']}")
                    if b.button("Forget", key=f"forget_{who}_{form}"):
                        D.forget_alias(who, form)
                        st.rerun()

    if not rows:
        st.info("No orders logged yet. Run a conversation in the first tab, or process an order in the owner view.")
    else:
        st.dataframe([dict(
            id=r["id"], when=r["when"].replace("T", " "), order=r["order_id"], chemist=d["customers"][r["customer_id"]]["name"],
            channel=r["channel"], decision=BADGE.get(r["decision"], r["decision"]), value=f"₹{r['value']:,.0f}",
            messages=r["messages"], waiting_on_buyer="yes" if r["open"] else "",
            owner=r["approval"] or "") for r in rows], hide_index=True, width="stretch")
        pick = st.selectbox("Open an order", [r["id"] for r in rows], key="h_pick", format_func=lambda i: next(
            f"#{r['id']} · {r['order_id']} · {d['customers'][r['customer_id']]['name']} · {r['decision']}"
            for r in rows if r["id"] == i))
        det = D.get_conversation(pick)
        if det:
            left, right = st.columns([3, 2])
            with left:
                st.markdown("**Conversation**")
                for t in det["turns"]:
                    with st.chat_message("user" if t["who"] == "buyer" else "assistant"):
                        if t["who"] == "buyer" and t["channel"] in ("voice", "photo"):
                            st.caption(("🎤 Voice note, transcribed" if t["channel"] == "voice"
                                        else "📷 Photo of the chit, read by OCR") + f" · {t['source']}")
                        st.text(t["text"])
                        if t["guard_passed"] is not None:
                            st.caption("✅ guard passed" if t["guard_passed"] else "⛔ guard blocked")
            with right:
                r = det["result"]
                st.markdown("**Lines and match confidence**")
                st.dataframe([dict(said=l["query"], qty=l["qty"], matched_to=l["match"]["brand"] or "-",
                                   confidence=l["match"]["confidence"], match=l["match"]["status"],
                                   fulfilment=(l["allocation"] or {}).get("status", "-")) for l in r["lines"]],
                             hide_index=True, width="stretch")
                st.markdown("**Why**")
                for why in r["reasons"] or ["All lines matched with high confidence and every rule passed."]:
                    st.write("• " + why)
                with st.expander("Structured JSON"):
                    st.json(public_json(r))

    with st.expander("Demo reset"):
        if st.checkbox("I understand this deletes the logged orders and conversations (not the approvals)", key="h_ok"):
            if st.button("Clear order history", key="h_clear"):
                D.clear_history()
                st.session_state.pop("conv", None)
                st.rerun()
