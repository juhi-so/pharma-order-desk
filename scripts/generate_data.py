"""Generate synthetic data for the pharma order desk.

All names, licences and numbers are fictional. Reference date is fixed so
expiry and overdue rules are reproducible.
"""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(7)
TODAY = date(2026, 12, 5)
OUT = Path(__file__).resolve().parent.parent / "data"
(OUT / "orders").mkdir(parents=True, exist_ok=True)


def write_csv(name, rows):
    path = OUT / name
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


# ---------------------------------------------------------------- catalogue
# sku, brand, generic, strength, pack, mrp, ptr, schedule, aliases
MEDS = [
    ("MED001", "Dolo 650", "Paracetamol", "650mg", "15 tabs/strip", 33.0, 26.0, "OTC", "dolo,dolo650,dolo 650,डोलो,dollo,dolo 650mg,dolo650mg,dolo-650,डोलो 650"),
    ("MED002", "Crocin Advance", "Paracetamol", "500mg", "15 tabs/strip", 20.0, 15.5, "OTC", "crocin,crocin advance,crocin 500,crocin adv,crocin advance 500,क्रोसिन"),
    ("MED003", "Pantop 40", "Pantoprazole", "40mg", "10 tabs/strip", 165.0, 128.0, "H", "pantop,pantop 40,पँटॉप,pentop,pentop 40,pantop40,pantop-40,panto,panto 40,pen top,पॅंटॉप,पँटोप,पेंटॉप,पैंटॉप"),
    ("MED004", "Pan 40", "Pantoprazole", "40mg", "15 tabs/strip", 185.0, 144.0, "H", "pan 40,pan40,pan,pan-40,pan 40mg,पॅन 40,पैन 40"),
    ("MED005", "Augmentin 625", "Amoxicillin+Clavulanate", "625mg", "10 tabs/strip", 224.0, 175.0, "H", "augmentin,augmentin 625,aug,aug 625,ऑगमेंटिन,augmentin625,augmentin-625,aug625,augmentin 625mg,amox clav 625,ऑग्मेंटिन"),
    ("MED006", "Azithral 500", "Azithromycin", "500mg", "5 tabs/strip", 119.0, 92.0, "H", "azithral,azee,azithro 500,azee 500,azee500,azithral500,azithral-500,azithro,azithromycin,azithromycin 500,एजिथ्राल"),
    ("MED007", "Cetzine", "Cetirizine", "10mg", "10 tabs/strip", 52.0, 40.0, "OTC", "cetzine,cetirizine,cetrizine,cetzine 10,cetzine10,cetrizin,cetzin,cetirizine 10,सेट्झीन"),
    ("MED008", "Allegra 120", "Fexofenadine", "120mg", "10 tabs/strip", 210.0, 163.0, "H", "allegra,allegra 120,allegra120,allegra 120mg,fexofenadine,fexo 120,अलेग्रा"),
    ("MED009", "Shelcal 500", "Calcium+Vit D3", "500mg", "15 tabs/strip", 118.0, 91.0, "OTC", "shelcal,shelcal 500,calcium,shelcal500,shelcal-500,shelcal 500mg,शेल्कल"),
    ("MED010", "Becosules", "B-Complex+Vit C", "cap", "20 caps/strip", 48.0, 37.0, "OTC", "becosules,becosule,b complex,becosules capsule,becosule capsules,b-complex,बीकोसूल्स"),
    ("MED011", "Glycomet GP 2", "Metformin+Glimepiride", "500/2mg", "10 tabs/strip", 98.0, 76.0, "H", "glycomet gp,glycomet gp2,glycomet gp 2,glycomet gp 2mg,glycomet-gp,glycomet gp tablet,gp 2"),
    ("MED012", "Glycomet 500 SR", "Metformin SR", "500mg", "20 tabs/strip", 41.0, 31.0, "H", "glycomet,glycomet 500,glycomet sr,glycomet 500 sr,glycomet500sr,glycomet-500,glycomet sr 500"),
    ("MED013", "Telma 40", "Telmisartan", "40mg", "15 tabs/strip", 172.0, 134.0, "H", "telma,telma 40,telma40,telma-40,telma 40mg,telmisartan,telmisartan 40,टेल्मा"),
    ("MED014", "Amlokind 5", "Amlodipine", "5mg", "15 tabs/strip", 56.0, 43.0, "H", "amlokind,amlokind 5,amlodipine,amlokind5,amlokind-5,amlokind 5mg,amlodipine 5,amlo"),
    ("MED015", "Ecosprin 75", "Aspirin", "75mg", "14 tabs/strip", 6.5, 5.0, "OTC", "ecosprin,ecosprin 75,aspirin 75,ecosprin75,ecosprin-75,ecosprin 75mg,ecospirin,aspirin 75mg"),
    ("MED016", "Rantac 150", "Ranitidine", "150mg", "30 tabs/strip", 42.0, 32.0, "OTC", "rantac,rantac 150,rantac150,rantac-150,rantac 150mg,ranitidine,ranitidine 150,रॅन्टॅक"),
    ("MED017", "Combiflam", "Ibuprofen+Paracetamol", "400/325mg", "20 tabs/strip", 46.0, 35.0, "OTC", "combiflam,combiflam tablet,combiflam tab,combi flam,combiflam 400,कॉम्बिफ्लॅम"),
    ("MED018", "Volini Gel 30g", "Diclofenac", "gel", "30g tube", 112.0, 87.0, "OTC", "volini,volini gel,volini gel 30g,volini 30g,volini tube,व्होलिनी"),
    ("MED019", "ORS Electral", "ORS", "sachet", "21.8g sachet", 21.0, 16.0, "OTC", "electral,ors,ors electral,ors sachet,ors powder,electral ors,ors electral powder,ओआरएस"),
    ("MED020", "Digene Gel 200ml", "Aluminium Hydroxide+Magnesium Hydroxide+Simethicone", "syrup", "200ml bottle", 118.0, 92.0, "OTC", "digene,digene gel,digene syrup,digene 200ml,digene gel 200ml,digene liquid,डायजीन"),
    ("MED021", "Montair LC", "Montelukast+Levocetirizine", "10/5mg", "10 tabs/strip", 189.0, 147.0, "H", "montair,montair lc,montek lc,montair-lc,montair lc tablet,montelukast levocetirizine,मोन्टेयर"),
    ("MED022", "Alprax 0.25", "Alprazolam", "0.25mg", "10 tabs/strip", 36.0, 28.0, "H1", "alprax,alprax 0.25,alprazolam,alprax0.25,alprax 0.25mg,alprax .25,अल्प्रॅक्स"),
    ("MED023", "Ascoril LS 100ml", "Ambroxol+Levosalbutamol", "syrup", "100ml bottle", 118.0, 92.0, "H", "ascoril,ascoril ls,cough syrup ascoril,ascoril ls syrup,ascoril ls 100ml,ascoril-ls,ascoril l s"),
    ("MED024", "Betadine 10% 100ml", "Povidone Iodine", "solution", "100ml bottle", 134.0, 104.0, "OTC", "betadine,betadine solution,betadine 10%,betadine 100ml,betadine liquid,बेटाडीन"),
    ("MED025", "Zifi 200", "Cefixime", "200mg", "10 tabs/strip", 98.0, 76.0, "H", "zifi,zifi 200,cefixime,zifi200,zifi-200,zifi 200mg,zifi tab,झिफी"),
    # same salts as Digene Gel: the agent can offer it when Digene cannot ship
    ("MED026", "Gelusil MPS 200ml", "Aluminium Hydroxide+Magnesium Hydroxide+Simethicone", "syrup", "200ml bottle", 112.0, 87.0, "OTC", "gelusil,gelusil mps,gelusil syrup,gelusil mps 200ml,gelusil liquid,gelusil mps syrup,जेलुसिल"),
]

# sku -> (qty strips, batch, expiry days from today)
STOCK = {
    "MED001": (400, "DL26A11", 540), "MED002": (250, "CR26B04", 420),
    "MED003": (180, "PT26C02", 380), "MED004": (90, "PN26A09", 300),
    "MED005": (60, "AG26D01", 260), "MED006": (45, "AZ26B07", 210),
    "MED007": (300, "CT26A03", 500), "MED008": (70, "AL26C05", 330),
    "MED009": (220, "SH26A02", 450), "MED010": (500, "BC26B01", 600),
    "MED011": (120, "GL26A04", 360), "MED012": (140, "GM26B02", 390),
    "MED013": (100, "TL26C01", 410), "MED014": (160, "AM26A05", 480),
    "MED015": (350, "EC26D02", 520), "MED016": (200, "RN26A01", 150),
    "MED017": (260, "CF26B06", 440), "MED018": (80, "VL26C03", 300),
    "MED019": (150, "ER26A08", 365),
    # near-expiry batch (<90 days): should not be sold
    "MED020": (50, "DG25D09", 45),
    "MED021": (12, "MT26B02", 280),   # low stock, drives partial fill
    "MED022": (30, "AX26A01", 200),   # schedule H1
    "MED023": (75, "AS26C04", 240), "MED024": (90, "BT26A06", 700),
    "MED025": (55, "ZF26B03", 270),
    "MED026": (90, "GS26B02", 400),
}

catalogue, stock = [], []
for sku, brand, generic, strength, pack, mrp, ptr, sched, aliases in MEDS:
    catalogue.append(dict(sku=sku, brand=brand, generic=generic, strength=strength,
                          pack=pack, mrp=mrp, ptr=ptr, schedule=sched, aliases=aliases))
    qty, batch, days = STOCK[sku]
    stock.append(dict(sku=sku, batch=batch, qty_strips=qty,
                      expiry=(TODAY + timedelta(days=days)).isoformat()))
write_csv("catalogue.csv", catalogue)
write_csv("stock.csv", stock)

# ---------------------------------------------------------------- customers
# id, name, city, language, credit_limit, outstanding, max_days_overdue, licence_expiry, licence_no
CUSTOMERS = [
    ("C001", "Shree Sai Medical", "Pune", "Hinglish", 150000, 42000, 0, "2028-03-31", "PUN/20B/2217"),
    ("C002", "Gajanan Medicals", "Nashik", "Marathi", 100000, 18000, 0, "2027-09-30", "NSK/20B/1184"),
    ("C003", "Om Chemist & Druggist", "Mumbai", "Hinglish", 250000, 246000, 12, "2027-06-30", "MUM/20B/9031"),
    ("C004", "Janseva Pharmacy", "Nagpur", "Marathi", 80000, 76000, 41, "2026-11-30", "NGP/20B/0765"),  # licence expired
    ("C005", "Vardhaman Medical Stores", "Aurangabad", "Hinglish", 120000, 30000, 0, "2028-01-31", "AUR/20B/0452"),
    ("C006", "Samarth Medico", "Kolhapur", "Marathi", 60000, 5000, 0, "2027-12-31", "KOP/20B/3340"),
    ("C007", "Apna Chemist", "Thane", "Hinglish", 200000, 95000, 5, "2027-08-31", "THN/20B/5512"),
    ("C008", "Lifeline Pharma Agency", "Mumbai", "Hinglish", 300000, 120000, 0, "2028-05-31", "MUM/20B/7788"),
]
customers = [dict(customer_id=c[0], name=c[1], city=c[2], language=c[3],
                  credit_limit=c[4], outstanding=c[5], max_days_overdue=c[6],
                  licence_expiry=c[7], licence_no=c[8]) for c in CUSTOMERS]
write_csv("customers.csv", customers)

# ---------------------------------------------------------------- payments
payments = []
pid = 1
for c in CUSTOMERS:
    n = random.randint(5, 8)
    for _ in range(n):
        invoice_date = TODAY - timedelta(days=random.randint(20, 240))
        due = invoice_date + timedelta(days=30)
        late = random.randint(0, 6) if c[6] == 0 else random.randint(max(c[6] - 5, 0), c[6] + 10)
        payments.append(dict(
            payment_id=f"P{pid:04d}", customer_id=c[0],
            invoice_date=invoice_date.isoformat(), due_date=due.isoformat(),
            amount=random.choice([8000, 12500, 18000, 24000, 31500, 47000]),
            paid_on=(due + timedelta(days=late)).isoformat(),
            days_late=late))
        pid += 1
write_csv("payments.csv", payments)

# ---------------------------------------------------------------- past orders
# What each chemist usually buys: (sku, typical strips). The agent uses this as history, never to auto-accept.
USUAL = {
    "C001": [("MED001", 20), ("MED007", 10), ("MED009", 12), ("MED003", 10)],
    "C002": [("MED004", 10), ("MED002", 5), ("MED006", 5), ("MED021", 20)],
    "C003": [("MED012", 30), ("MED013", 20), ("MED014", 15), ("MED015", 40)],
    "C004": [("MED016", 20), ("MED003", 10), ("MED002", 10), ("MED022", 5)],
    "C005": [("MED005", 10), ("MED006", 5), ("MED008", 10), ("MED001", 20)],
    "C006": [("MED021", 10), ("MED006", 5), ("MED001", 15), ("MED009", 10)],
    "C007": [("MED019", 20), ("MED017", 50), ("MED018", 10), ("MED014", 15), ("MED020", 12)],
    "C008": [("MED013", 40), ("MED005", 25), ("MED003", 50), ("MED008", 20)],
}
hist_rng = random.Random(11)  # separate generator so the other files do not change
past = []
for cid, usual in USUAL.items():
    for k in range(5):
        when = TODAY - timedelta(days=3 + k * 21 + hist_rng.randint(0, 9))
        for sku, qty in hist_rng.sample(usual, k=hist_rng.randint(3, min(4, len(usual)))):
            past.append(dict(customer_id=cid, order_date=when.isoformat(), sku=sku,
                             qty=max(1, round(qty * hist_rng.choice([0.5, 1, 1, 1, 1.5])))))
past.sort(key=lambda r: (r["customer_id"], r["order_date"]))
write_csv("past_orders.csv", past)

_last = max(r["order_date"] for r in past if r["customer_id"] == "C007")
LAST_ORDER_LINES = [[r["sku"], r["qty"]] for r in past if r["customer_id"] == "C007" and r["order_date"] == _last]

# ---------------------------------------------------------------- rules
rules = {
    "min_shelf_life_days": 90,
    "credit": {
        "hold_if_over_limit": True,
        "hold_if_max_days_overdue_gt": 30,
        "needs_approval_if_order_value_gt": 15000,
    },
    "licence": {"hold_if_licence_expired": True, "schedule_h1_needs_valid_licence": True},
    "match": {"auto_accept_confidence": 0.85, "ask_below_confidence": 0.85, "no_match_below": 0.40},
    "approval": "Any order that commits credit goes to a human approval queue.",
    "payment": {"credit_days": 30},
    "delivery": {
        "cutoff_hour": 14,          # approved before 2 pm: next day; after: the day after
        "lead_days": 1,
        "default_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "routes": {                 # the days a delivery van goes to each city
            "Mumbai": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "Thane": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "Pune": ["Mon", "Wed", "Fri"],
            "Nashik": ["Tue", "Fri"],
            "Nagpur": ["Wed", "Sat"],
            "Aurangabad": ["Tue", "Thu", "Sat"],
            "Kolhapur": ["Mon", "Thu"],
        },
    },
}
(OUT / "rules.json").write_text(json.dumps(rules, indent=2), encoding="utf-8")
print("rules.json written")

# ---------------------------------------------------------------- orders
ORDERS = [
    dict(order_id="O01", customer_id="C001", channel="text", language="Hinglish",
         raw="Bhaiya Dolo 650 ke 20 patte, Cetzine 10 patte aur Becosules 15 patte bhej dena kal subah tak",
         expected=dict(decision="accept", lines=[["MED001", 20], ["MED007", 10], ["MED010", 15]],
                       note="Clean order. 'patte' means strips.")),
    dict(order_id="O02", customer_id="C008", channel="text", language="Hinglish",
         raw="Pan 40 chahiye 10 strip aur Shelcal ke 12 patte",
         expected=dict(decision="ask", lines=[["MED009", 12]],
                       note="'Pan 40' is ambiguous: Pan 40 (MED004) vs Pantop 40 (MED003). Agent asks which brand.")),
    dict(order_id="O03", customer_id="C005", channel="text", language="Hinglish",
         raw="Glycomet GP wala 20 strip aur Telma 40 ke 10 strip bhejo",
         expected=dict(decision="accept", lines=[["MED011", 20], ["MED013", 10]],
                       note="Messy match: 'Glycomet GP wala' must resolve to Glycomet GP 2, not Glycomet 500 SR.")),
    dict(order_id="O04", customer_id="C003", channel="text", language="Hinglish",
         raw="Augmentin 625 ke 30 strip aur Azithral 500 ke 20 strip urgent chahiye",
         expected=dict(decision="hold", lines=[["MED005", 30], ["MED006", 20]],
                       note="Held by rule: order value (about 7090) on top of 246000 outstanding exceeds the 250000 credit limit, and 12 days overdue.")),
    dict(order_id="O05", customer_id="C002", channel="voice", language="Marathi",
         script="दादा, डोलो ६५० चे वीस पट्टे, पँटॉप ४० चे दहा पट्टे आणि सेट्झिन पाच पट्टे उद्या सकाळी पाठवा.",
         roman="Dada, Dolo 650 che vees patte, Pantop 40 che dahaa patte ani Cetzine paach patte udya sakali pathva.",
         expected=dict(decision="accept", lines=[["MED001", 20], ["MED003", 10], ["MED007", 5]],
                       note="Marathi voice note, three lines.")),
    dict(order_id="O06", customer_id="C006", channel="voice", language="Marathi",
         script="Montair LC चे वीस पट्टे हवे आहेत, आणि अॅझिथ्रल ५०० चे पाच पट्टे.",
         roman="Montair LC che vees patte have aahet, ani Azithral 500 che paach patte.",
         expected=dict(decision="partial", lines=[["MED021", 20], ["MED006", 5]],
                       note="Montair LC has only 12 strips: partial fill of 12, rest backordered. Reply in Marathi.")),
    dict(order_id="O07", customer_id="C007", channel="photo", language="Hinglish",
         chit=["Combiflam 50", "Volini gel 10", "Electrol 20", "Amlokind 5  -  15", "Digene gel 12"],
         expected=dict(decision="ask", lines=[["MED017", 50], ["MED018", 10], ["MED014", 15], ["MED020", 12]],
                       note="Handwritten chit. 'Electrol' is close to ORS Electral but not exact: the agent asks instead of guessing. Digene batch expires in 45 days, below the 90 day rule: that line is held. The rest is read correctly.")),
    dict(order_id="O15", customer_id="C007", channel="text", language="Hinglish",
         raw="Pichli baar jaisa hi bhej do",
         expected=dict(decision="ask", lines=LAST_ORDER_LINES,
                       note="'Same as last time': the agent shows the last order from history and asks before repeating it.")),
    dict(order_id="O08", customer_id="C004", channel="text", language="Marathi",
         raw="Alprax 0.25 चे १० पट्टे आणि Rantac १५० चे २० पट्टे पाठवा",
         expected=dict(decision="hold", lines=[["MED022", 10], ["MED016", 20]],
                       note="Held by rule: Schedule H1 drug (Alprax) and retailer's drug licence expired 2026-11-30. Also 41 days overdue.")),
    dict(order_id="O09", customer_id="C001", channel="text", language="Hinglish",
         raw="Zinetac 150 ke 10 patte aur Dolo 650 ke 10 patte bhejna",
         expected=dict(decision="partial", lines=[["MED001", 10]],
                       note="'Zinetac' is not in the catalogue (nearest is Rantac 150, low confidence). Agent says no match instead of guessing, accepts Dolo.")),
    dict(order_id="O10", customer_id="C008", channel="photo", language="Hinglish",
         chit=["Telma 40 - 40 strip", "Augmentin 625 - 25 strip", "Pantop 40 - 50 strip", "Allegra 120 - 20 strip"],
         expected=dict(decision="needs_approval", lines=[["MED013", 40], ["MED005", 25], ["MED003", 50], ["MED008", 20]],
                       note="Large order (about 19400), above the 15000 owner-approval threshold, within credit limit. Goes to the human approval queue as high value.")),
    dict(order_id="O11", customer_id="C005", channel="text", language="Hinglish",
         raw="Azee 500 ke 5 patte, Aug 625 ke 10 patte aur Dolo ke 20 patte",
         expected=dict(decision="accept", lines=[["MED006", 5], ["MED005", 10], ["MED001", 20]],
                       note="Shorthand names: 'Azee' is Azithral 500, 'Aug 625' is Augmentin 625, bare 'Dolo' is Dolo 650.")),
    dict(order_id="O12", customer_id="C002", channel="text", language="Marathi",
         raw="Pan चे १० पट्टे आणि Crocin ५ पट्टे",
         expected=dict(decision="ask", lines=[["MED002", 5]],
                       note="Bare 'Pan' fits both Pan 40 and Pantop 40: agent asks which one, in Marathi.")),
    dict(order_id="O13", customer_id="C005", channel="photo", language="Hinglish",
         chit=["Aug 625 - 5", "Azee - 10", "Panto 40 - 10", "Cetzine - 15", "Glyco GP - 10"],
         expected=dict(decision="ask", lines=[["MED005", 5], ["MED006", 10], ["MED003", 10], ["MED007", 15]],
                       note="Handwritten shorthand chit. Four short forms resolve from the alias list; 'Glyco GP' is not a known short form, "
                            "so the agent asks. Once the owner confirms it means Glycomet GP 2, that chemist's short form is remembered.")),
]
ORDERS.sort(key=lambda o: o["order_id"])
(OUT / "orders" / "orders.json").write_text(
    json.dumps(ORDERS, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"orders.json: {len(ORDERS)} orders")

# guide for the person recording voice notes and photographing chits
lines = ["# Inputs to create by hand\n",
         "Record each voice note on your phone (10 to 15 seconds) and save as `data/orders/audio/<order_id>.m4a`.",
         "Write each chit on paper, photograph it and save as `data/orders/photos/<order_id>.jpg`.\n"]
for o in ORDERS:
    if o["channel"] == "voice":
        lines += [f"## {o['order_id']} (voice, {o['language']}, customer {o['customer_id']})",
                  f"Say: {o['script']}", f"Roman: {o['roman']}\n"]
    elif o["channel"] == "photo":
        lines += [f"## {o['order_id']} (photo, {o['language']}, customer {o['customer_id']})",
                  "Write on paper, one per line:"] + [f"- {c}" for c in o["chit"]] + [""]
(OUT / "orders" / "INPUTS_TO_CREATE.md").write_text("\n".join(lines), encoding="utf-8")
print("INPUTS_TO_CREATE.md written")
