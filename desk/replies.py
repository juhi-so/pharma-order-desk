"""Reply drafts in the buyer's language (Hinglish or Marathi).

Replies never quote credit figures. An accepted order is acknowledged as
"received, being confirmed": the real confirmation goes out only after a
person approves it.
"""

T = {
    "Hinglish": dict(
        hi="Namaste {name},",
        got="Aapka order mil gaya hai:",
        pending="Owner ki approval ke baad hum confirm karenge aur dispatch karenge.",
        line_ok="{brand}: {qty} patte",
        line_part="{brand}: abhi {filled} patte de payenge, baaki {short} stock aane par.",
        line_expiry="{brand}: abhi nahi bhej sakte (batch ki expiry paas hai).",
        line_oos="{brand}: abhi stock mein nahi hai.",
        ask_one="Aapne '{query}' likha hai. Kya aapka matlab {option} hai? Haan ya nahi bata dijiye.",
        ask_qty="'{query}' ke kitne patte chahiye, yeh samajh nahi aaya. Kripya quantity bhej dijiye.",
        no_match="'{query}' hamare catalogue mein nahi mila. Kya aap sahi naam ya photo bhej sakte hain?",
        ask="Aapne '{query}' likha hai. Kaunsa chahiye: {options}? Bata dijiye, hum order aage badhate hain.",
        hold_credit="Aapka order abhi hold par hai. Kripya purana payment clear karke humse baat kijiye.",
        hold_licence="Aapke drug licence ki validity khatam dikh rahi hai. Renewed licence ki copy bhej dijiye, "
                     "uske baad hum order aage badhayenge.",
        sub_offer="{brand} abhi nahi bhej sakte. Kya uski jagah {sub} bhej dein? Salt aur strength wahi hai ({salt}). "
                  "Haan ya nahi bata dijiye.",
        line_sub="{brand}: {qty} patte ({orig} ki jagah)",
        reorder_offer="Pichli baar ({date}) aapne yeh mangaya tha: {items}. Kya wahi bhej dein? Haan ya nahi bata dijiye.",
        empty="Kripya bataiye kaunsi dawai aur kitni chahiye.",
        bye="Dhanyavaad.",
        approved="Aapka order approve ho gaya hai:",
        delivery="Delivery: {when}.",
        reminder="Aapka payment baaki hai: ₹{amount}. Kripya jaldi clear kar dijiye. Payment bhej diya ho to bata dijiye.",
        reminder_overdue="Aapka payment baaki hai: ₹{amount}, aur ek bill {days} din se due hai. "
                         "Kripya jaldi clear kar dijiye. Payment bhej diya ho to bata dijiye.",
        paid="Aapka ₹{amount} ka payment mil gaya hai.",
    ),
    "Marathi": dict(
        hi="नमस्कार {name},",
        got="तुमचा ऑर्डर मिळाला आहे:",
        pending="मालकांच्या मंजुरीनंतर आम्ही कन्फर्म करू आणि पाठवू.",
        line_ok="{brand}: {qty} पट्टे",
        line_part="{brand}: सध्या {filled} पट्टे देऊ शकतो, उरलेले {short} स्टॉक आल्यावर.",
        line_expiry="{brand}: सध्या पाठवता येणार नाही (बॅचची एक्सपायरी जवळ आहे).",
        line_oos="{brand}: सध्या स्टॉकमध्ये नाही.",
        ask_one="तुम्ही '{query}' लिहिले आहे. तुम्हाला {option} म्हणायचे आहे का? होय किंवा नाही सांगा.",
        ask_qty="'{query}' चे किती पट्टे हवे ते समजले नाही. कृपया प्रमाण सांगा.",
        no_match="'{query}' आमच्या कॅटलॉगमध्ये सापडले नाही. कृपया बरोबर नाव किंवा फोटो पाठवा.",
        ask="तुम्ही '{query}' लिहिले आहे. कोणते हवे: {options}? कृपया सांगा, मग ऑर्डर पुढे नेतो.",
        hold_credit="तुमचा ऑर्डर सध्या थांबवला आहे. कृपया जुने पेमेंट क्लिअर करून आमच्याशी संपर्क साधा.",
        hold_licence="तुमच्या ड्रग लायसन्सची मुदत संपलेली दिसते. नूतनीकरण केलेल्या लायसन्सची प्रत पाठवा, "
                     "त्यानंतर ऑर्डर पुढे नेऊ.",
        sub_offer="{brand} सध्या पाठवता येणार नाही. त्याऐवजी {sub} पाठवू का? सॉल्ट आणि स्ट्रेंथ तीच आहे ({salt}). "
                  "होय किंवा नाही सांगा.",
        line_sub="{brand}: {qty} पट्टे ({orig} ऐवजी)",
        reorder_offer="मागच्या वेळी ({date}) तुम्ही हे मागवले होते: {items}. तेच पाठवू का? होय किंवा नाही सांगा.",
        empty="कृपया कोणते औषध आणि किती हवे ते सांगा.",
        bye="धन्यवाद.",
        approved="तुमचा ऑर्डर मंजूर झाला आहे:",
        delivery="डिलिव्हरी: {when}.",
        reminder="तुमचे पेमेंट बाकी आहे: ₹{amount}. कृपया लवकर भरा. पेमेंट केले असल्यास कळवा.",
        reminder_overdue="तुमचे पेमेंट बाकी आहे: ₹{amount}, आणि एक बिल {days} दिवसांपासून थकले आहे. "
                         "कृपया लवकर भरा. पेमेंट केले असल्यास कळवा.",
        paid="तुमचे ₹{amount} चे पेमेंट मिळाले.",
    ),
}


def draft(customer, decision, line_results, blocks, reorder=None):
    t = T[customer["language"] if customer["language"] in T else "Hinglish"]
    out = [t["hi"].format(name=customer["name"])]

    if decision == "hold":
        codes = {b["code"] for b in blocks}
        out.append(t["hold_licence"] if "licence_expired" in codes else t["hold_credit"])
        out.append(t["bye"])
        return "\n".join(out)

    if reorder and reorder["answer"] is None:  # one question at a time: confirm the repeat order first
        items = ", ".join(f"{i['brand']} x {i['qty']}" for i in reorder["items"])
        out.append(t["reorder_offer"].format(date=reorder["date"], items=items))
        out.append(t["bye"])
        return "\n".join(out)

    shipped, notes, questions = [], [], []  # one question at a time, so a "haan" is never ambiguous
    for l in line_results:
        sb = l.get("substitute")
        if sb and sb["answer"] is None:
            questions.append(t["sub_offer"].format(brand=l["match"]["brand"], sub=sb["brand"],
                                               salt=f"{sb['generic']} {sb['strength']}"))
            continue
        if sb and sb["answer"] == "yes":
            a2 = sb["allocation"]
            if a2["status"] == "ok":
                shipped.append(t["line_sub"].format(brand=sb["brand"], qty=l["qty"], orig=l["match"]["brand"]))
            else:
                shipped.append(t["line_part"].format(brand=sb["brand"], filled=a2["filled"], short=a2["short"]))
            continue
        if l.get("qty_missing"):
            questions.append(t["ask_qty"].format(query=l["match"]["brand"] or l["query"]))
        elif l["match"]["status"] == "no_match":
            questions.append(t["no_match"].format(query=l["query"]))
        elif l["match"]["status"] == "ask":
            plaus = l["match"].get("plausible") or l["match"]["alternatives"][:1]
            if len(plaus) == 1:
                questions.append(t["ask_one"].format(query=l["query"], option=plaus[0]["brand"]))
            else:
                opts = " / ".join(a["brand"] for a in plaus[:3])
                questions.append(t["ask"].format(query=l["query"], options=opts))
        else:
            a, brand = l["allocation"], l["match"]["brand"]
            if a["status"] == "ok":
                shipped.append(t["line_ok"].format(brand=brand, qty=l["qty"]))
            elif a["status"] == "partial":
                shipped.append(t["line_part"].format(brand=brand, filled=a["filled"], short=a["short"]))
            elif a["status"] == "held_expiry":
                notes.append(t["line_expiry"].format(brand=brand))
            else:
                notes.append(t["line_oos"].format(brand=brand))

    if shipped:
        out.append(t["got"])
        out += ["- " + s for s in shipped]
    out += notes + questions[:1]
    if not shipped and not notes and not questions:
        out.append(t["empty"])
    if shipped and decision != "ask":
        out.append(t["pending"])
    out.append(t["bye"])
    return "\n".join(out)


def _t(customer):
    return T[customer["language"] if customer["language"] in T else "Hinglish"]


def confirmation(customer, items, delivery_label):
    """Sent after the owner approves. items = [(brand, qty), ...] actually shipping. No money figures."""
    t = _t(customer)
    out = [t["hi"].format(name=customer["name"]), t["approved"]]
    out += ["- " + t["line_ok"].format(brand=b, qty=q) for b, q in items]
    out += [t["delivery"].format(when=delivery_label), t["bye"]]
    return "\n".join(out)


def reminder(customer, amount, overdue_days=0):
    t = _t(customer)
    body = (t["reminder_overdue"].format(amount=f"{amount:,.0f}", days=overdue_days) if overdue_days
            else t["reminder"].format(amount=f"{amount:,.0f}"))
    return "\n".join([t["hi"].format(name=customer["name"]), body, t["bye"]])


def payment_thanks(customer, amount):
    t = _t(customer)
    return "\n".join([t["hi"].format(name=customer["name"]), t["paid"].format(amount=f"{amount:,.0f}"), t["bye"]])
