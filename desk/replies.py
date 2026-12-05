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
        ask_qty="'{query}' ke kitne patte chahiye, yeh samajh nahi aaya. Kripya quantity bhej dijiye.",
        no_match="'{query}' hamare catalogue mein nahi mila. Kya aap sahi naam ya photo bhej sakte hain?",
        ask="Aapne '{query}' likha hai. Kaunsa chahiye: {options}? Bata dijiye, hum order aage badhate hain.",
        hold_credit="Aapka order abhi hold par hai. Kripya purana payment clear karke humse baat kijiye.",
        hold_licence="Aapke drug licence ki validity khatam dikh rahi hai. Renewed licence ki copy bhej dijiye, "
                     "uske baad hum order aage badhayenge.",
        bye="Dhanyavaad.",
    ),
    "Marathi": dict(
        hi="नमस्कार {name},",
        got="तुमचा ऑर्डर मिळाला आहे:",
        pending="मालकांच्या मंजुरीनंतर आम्ही कन्फर्म करू आणि पाठवू.",
        line_ok="{brand}: {qty} पट्टे",
        line_part="{brand}: सध्या {filled} पट्टे देऊ शकतो, उरलेले {short} स्टॉक आल्यावर.",
        line_expiry="{brand}: सध्या पाठवता येणार नाही (बॅचची एक्सपायरी जवळ आहे).",
        line_oos="{brand}: सध्या स्टॉकमध्ये नाही.",
        ask_qty="'{query}' चे किती पट्टे हवे ते समजले नाही. कृपया प्रमाण सांगा.",
        no_match="'{query}' आमच्या कॅटलॉगमध्ये सापडले नाही. कृपया बरोबर नाव किंवा फोटो पाठवा.",
        ask="तुम्ही '{query}' लिहिले आहे. कोणते हवे: {options}? कृपया सांगा, मग ऑर्डर पुढे नेतो.",
        hold_credit="तुमचा ऑर्डर सध्या थांबवला आहे. कृपया जुने पेमेंट क्लिअर करून आमच्याशी संपर्क साधा.",
        hold_licence="तुमच्या ड्रग लायसन्सची मुदत संपलेली दिसते. नूतनीकरण केलेल्या लायसन्सची प्रत पाठवा, "
                     "त्यानंतर ऑर्डर पुढे नेऊ.",
        bye="धन्यवाद.",
    ),
}


def draft(customer, decision, line_results, blocks):
    t = T[customer["language"] if customer["language"] in T else "Hinglish"]
    out = [t["hi"].format(name=customer["name"])]

    if decision == "hold":
        codes = {b["code"] for b in blocks}
        out.append(t["hold_licence"] if "licence_expired" in codes else t["hold_credit"])
        out.append(t["bye"])
        return "\n".join(out)

    shipped, notes = [], []
    for l in line_results:
        if l.get("qty_missing"):
            notes.append(t["ask_qty"].format(query=l["match"]["brand"] or l["query"]))
        elif l["match"]["status"] == "no_match":
            notes.append(t["no_match"].format(query=l["query"]))
        elif l["match"]["status"] == "ask":
            opts = " / ".join(a["brand"] for a in l["match"]["alternatives"][:2])
            notes.append(t["ask"].format(query=l["query"], options=opts))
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
    out += notes
    if shipped and decision != "ask":
        out.append(t["pending"])
    out.append(t["bye"])
    return "\n".join(out)
