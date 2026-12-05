"""Streamlit demo: a WhatsApp-style order desk with an owner approval queue.

    streamlit run app.py
"""
import json
import tempfile
from pathlib import Path

import streamlit as st

from desk import data as D
from desk.agent import get_data, process, public_json
from desk.sie_io import SIE

st.set_page_config(page_title="Pharma Order Desk", page_icon="💊", layout="wide")

d = get_data()
sie = SIE()
BADGE = {"accept": "🟢 Accept", "partial": "🟡 Partly fill", "ask": "🔵 Ask the buyer",
         "hold": "🔴 Hold (rule)", "needs_approval": "🟠 High value, approve"}

st.title("💊 Pharma Order Desk")
st.caption("WhatsApp orders in Hinglish and Marathi → structured, credit-checked, ready for the owner to approve.")
with st.sidebar:
    st.subheader("Models")
    st.write("SIE live" if sie.live else "SIE offline (local fallback, key not set)")
    if sie.last_error:
        st.warning(sie.last_error)
    st.caption("Every SIE call is labelled 'sie' or 'offline' in the input source line.")

tab_desk, tab_queue = st.tabs(["Order desk", "Approval queue"])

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
                cols = st.columns(len(l["match"]["alternatives"][:3]) + 1)
                cols[0].write(f"'{l['query']}' means:")
                for j, alt in enumerate(l["match"]["alternatives"][:3]):
                    if cols[j + 1].button(alt["brand"], key=f"learn{i}{j}{alt['sku']}"):
                        D.learn_alias(res["customer_id"], l["query"], alt["sku"])
                        o, a, im = st.session_state["args"]
                        st.session_state["res"] = process(o, sie, a, im)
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
            if status == "pending":
                a, b = st.columns(2)
                if a.button("Approve and send", key=f"a{oid}"):
                    D.decide_approval(oid, "approved")
                    st.rerun()
                if b.button("Reject", key=f"r{oid}"):
                    D.decide_approval(oid, "rejected")
                    st.rerun()
