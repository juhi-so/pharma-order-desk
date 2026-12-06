- **Workflow:** A pharma wholesale distributor in India gets 100+ orders a day from chemists on WhatsApp. A staff member retypes each one, matches the medicine names to stock, checks credit and replies. The credit, expiry and licence rules live in the owner's head.
- **Input:** Hinglish and Marathi text, voice notes and photos of handwritten chits, plus the distributor's catalogue, stock, customer list and payment history.
- **Action:** Extracts the order lines, matches each to a catalogue item with a confidence score, checks stock, shelf life, licence, credit limit and overdue invoices, then accepts, part-fills, holds or asks the chemist. The owner gets a plain English checklist (exact medicine name, ID, units, store) and presses Confirm; the agent then schedules the delivery and raises the invoice, and drafts a guarded reply in the chemist's language. Anything that commits money waits for that click (an optional Autopilot, off by default, can skip it for trusted chemists' clean orders). Every order produces JSON.
- **Proof:** A demo of five cases across text, voice and photo in Hinglish and Marathi, including a messy match, a case where the agent asks instead of guessing, and a case held by a rule (see [DEMO.md](DEMO.md)). Labelled sample orders and an evaluation script are in `data/orders/` and `scripts/evaluate.py`.

# Parcha: the pharma order desk agent

Superlinked has permission to republish this project as an example.

*Parcha* is the handwritten chit a chemist sends with an order; this agent turns every chit, voice note and photo into a clean order. Built for Infer-a-thon with Superlinked, Track 1: Agentic Businesses in India. The app is for the distributor's owner and staff. An order arrives however it arrives (typed or forwarded text, a voice note, a photo of a chit, or the owner speaking it to the agent). The agent reads it, works out what was ordered, applies the owner's rules, and shows a clean English checklist to confirm. Confirmed orders go on to delivery scheduling, invoicing and payment tracking.

Design and the full rulebook: [ARCHITECTURE.md](ARCHITECTURE.md).

## What already exists, and what this adds

Indian distributors already have ordering software. As far as I could find from their public pages:

- **Pharmarack** is a B2B ordering marketplace where chemists order from distributors in an app, with AI-assisted search.
- **Marg ERP** is the common distributor billing system; it supports ERP-to-ERP ordering and importing a purchase from a photo of a bill.
- **LOGIC ERP** has a voice order feature for a distributor's own sales team, speaking orders into a mobile app in Hindi, Tamil or English.

These start from a structured order inside an app or ERP. The chemist who just sends a WhatsApp voice note or a photo of a chit is not served by any of them, and none of the pages I found describe checking an order against credit, overdue invoices and licence, or holding it for the owner with the reasons.

What this agent does that those do not:

| | App / ERP ordering | This agent |
|---|---|---|
| Takes the order from | Structured entry | Free WhatsApp text, voice notes, photos of handwritten chits |
| Languages | Mostly English UI | Hinglish and Marathi, replies in the same language |
| Unclear medicine name | Search box | Confidence score; asks the chemist one question instead of guessing; says "no match" when nothing fits |
| Chemist's own short forms ("Azee", "Aug 625") | Not handled | Learned per chemist after one confirmation |
| Credit, overdue, licence, expiry | Checked in the ERP after entry | Applied before any reply, with a plain-words reason for the owner |
| Out of stock or short-dated | Line is rejected | Offers a same-composition replacement, only with the chemist's yes and the owner's approval |
| "Same as last time" | Reorder button | Reads it from the message, shows the last order and asks to confirm |
| Staff speak the order | Typing | Say "Apna Chemist ka order hai, ..."; it finds the chemist and asks if unsure |
| Delivery and payments | Separate screens | Delivery day from the route, invoice on approval, payments lift credit holds |
| Money commitment | Whoever is logged in | Always waits for the owner |

I have not used these products; the comparison is from their own public descriptions and may be incomplete.

## What it does

1. **Reads** text directly, voice notes with SIE Whisper, photos with SIE LightOnOCR. In the apps you can also **speak a command** ("Apna Chemist ka order hai, Dolo 650 ke bees patte"): the agent works out which chemist it is from, shows what it heard, and asks if it is not sure. Voice can never approve an order.
2. **Parses** lines in Hinglish and Marathi: Devanagari digits, number words, "patte" and "strip", lines with no quantity.
3. **Matches** each line to the catalogue with a confidence score. Above 0.85 it is accepted; between 0.40 and 0.85 it is a question; below 0.40 it is "no match". The SIE reranker only reorders plausible candidates; it can never invent one.
4. **Applies the rules** in `data/rules.json`: stock, 90-day minimum shelf life, licence validity, Schedule H1, credit limit, invoices overdue more than 30 days, orders above ₹15,000.
5. **Decides** in one fixed priority: hold, then ask, then needs approval, then partial, then accept.
6. **Shows the owner an English checklist.** Whatever the input, the owner sees the store, the exact catalogue name, the exact ID and the units for every line, in English, with one **Confirm** button. A line the agent is not sure about has to be picked by the owner first (the choice is remembered for that chemist). Nothing is guessed.
7. **Drafts a reply in the chemist's language, behind a guard.** Hinglish or Marathi, checked by SIE GLiGuard plus a local policy check; a reply that fails is not shown as safe. It is an optional draft under the order; the app never sends it for you.
8. **Holds for the owner.** Every order that commits money waits for the Confirm click. A rule hold (credit, overdue) needs an extra "confirm anyway"; an expired drug licence cannot be overridden. **Autopilot** is off until the owner switches it on: after a chemist's last 5 orders were confirmed with no edits, a clean typed order under ₹15,000 from that chemist is confirmed without asking. Voice notes, photos, anything unusual, a possible duplicate, an overdue chemist or a rule hold always still wait. Any edit, rejection or cancellation resets that chemist's count.
9. **Schedules delivery and keeps the money straight.** When an order is confirmed, the agent picks the delivery day from the chemist's route (for example Pune: Mon, Wed, Fri), raises an invoice for what actually ships, and writes the confirmation in the chemist's language. The owner records payments (typed, or spoken and confirmed with a button), sees who owes what, and gets reminders drafted. Credit checks use the live balance, so a payment that clears an old balance lifts a hold. Nothing moves real money.
10. **Shows how the business is doing.** A Business overview page: sales by month, best sellers, biggest stores and cities, money owed by how late, medicines running low (with a suggested buy) and batches close to expiry. The six-month sales history is sample data made for the demo and is labelled as such; orders confirmed in the app are added to it live. Also an **Invoices** page (raised on Confirm, paid or open, with a printable copy), a **Medicines & stores** page (stock, batch, expiry, short names, credit limit, licence, standing) and CSV export of medicines, stores, orders and invoices.

11. **Looks twice at the odd ones.** A quantity far above what that chemist has ever bought (probably a typo) and an order that repeats one entered in the last 24 hours go to priority review. A near-match such as Montek vs Montair, or Glycomet 500 vs Glycomet 500 SR, is asked about rather than accepted.
12. **Remembers.** Every conversation, line, confidence, decision and approval is logged in SQLite, and the owner sees the chemist's history next to the order. History is context only; it never makes the agent skip a question.
13. **Emits JSON** for every order (`desk/agent.py: public_json`).

## Run it

Needs Python 3.10+ and, for the web UI, Node 18+.

```bash
pip install -r requirements.txt
python scripts/generate_data.py        # rebuild the synthetic data (also resets the sample orders)
```

Put your Superlinked key in a `.env` file (never committed):

```
SIE_API_KEY=your_key
```

Without a key the screen says **offline** and uses fallback text for voice and photos. It never pretends a model ran.

**Older, simpler Streamlit app** (the first version: chat with the chemist and an approval queue; the web app below is the main one):

```bash
python -m streamlit run app.py          # on Windows: run_app.bat
```

**Web app, the main one** (React + FastAPI). Pages: Add an order, Orders, Deliveries, Payments & dues, Invoices, Medicines & stores, Business overview, Activity log, How it decides:

```bash
npm install
npm run dev                             # API on :8000, UI on :5173
```

**Checks:**

```bash
python scripts/evaluate.py              # 14 labelled orders, offline
python scripts/evaluate.py --live       # same, through SIE
python scripts/test_learning.py
python scripts/test_dialog.py
python scripts/test_history.py
python scripts/test_features.py
python scripts/test_voice.py
python scripts/test_money.py
python scripts/test_books.py           # products, stores, invoices, printable invoice, CSV
python scripts/test_overview.py        # business overview and sample history
python scripts/test_orders.py          # order book: checklist, edits, confirm, holds, autopilot, cancel
python scripts/stress_test.py          # 400 messy synthetic orders, ~1,000 lines
python scripts/test_permutations.py    # ~17,000 ways of phrasing an order (English, Hinglish, Marathi)
python scripts/demo_setup.py           # reset and load demo data before recording
python scripts/digest.py               # the owner's summary
```

## Results

Offline, on the written text of the 14 sample orders: 14 of 14 decisions, 14 of 14 line sets, 14 of 14 guard checks. That run does not use the voice or photo models.

**Stress test** (`scripts/stress_test.py`, offline matching, no SIE): five runs of 400 messy synthetic orders, about 5,000 lines in all, written with typos, truncations, missing strengths, missing quantities, Devanagari digits, number words and brands that are not in the catalogue. **Zero wrong accepts.** About three quarters of the orderable lines were accepted without a question; the rest were asked. This measures the matcher on synthetic mess, not real chits.

Live through SIE (full run on 6 Dec 2026 with the current code, 13 orders): decisions 11 of 13, lines 10 of 13, guard 13 of 13. The misses are on the Marathi voice notes and the very messy handwritten chit, where the speech or OCR model garbles a medicine name; the agent ends those as questions for the owner rather than confirming them. Re-run `python scripts/evaluate.py --live` to reproduce.

## Limits, stated plainly

- **Marathi voice.** Whisper is the only speech model on SIE that covers Marathi, and it garbles medicine names. The agent asks rather than guesses.
- **Very messy handwriting** is asked about, not matched.
- **All data is synthetic.** The chemists, licences, prices, stock and purchase history are made up for the demo.
- **Replacement rules are simplified.** Same generic, strength and schedule; never Schedule H1 or X. A real distributor needs its own composition data.
- **Payments are records, not transfers.** The agent records what the owner confirms and drafts reminders; it does not connect to UPI or a bank, and does not send messages. Stock is not reserved when an order is approved.
- **No live WhatsApp connection yet.** Orders are pasted, uploaded or spoken into the app. See Future scope below, including a policy point to check first.

## Future scope

- **Forward from WhatsApp.** The owner long-presses a chemist's message, voice note or photo and shares it to the agent
  (a web app can register as a share target on Android), choosing the chemist by saying the name. It lands in the same
  checklist with the same Confirm button. Nothing new is needed on the decision side: the reader, matcher, rules and
  approval gate are channel-agnostic.
- **A WhatsApp number for the agent.** Technically this is the WhatsApp Business Platform (Cloud API): a webhook for
  incoming text, voice notes and photos, media download into the same Whisper and OCR calls, reply buttons for
  Confirm / Reject, and a rule that only the owner's registered number can confirm. The catch is policy: WhatsApp's
  business policies list pharmaceuticals as prohibited, so a distributor would need to check this with Meta or a
  Business Solution Provider before building on it. A Telegram bot or the share-target route above does not have that problem.
- Roles and logins (owner, staff, delivery), purchase orders to manufacturers, order lifecycle (packed, shipped, delivered)
  and notifications.

## Layout

```
desk/        pipeline: parse, match, rules, agent, orders (the order book), fulfil, ledger, replies, SIE calls, data
api/         FastAPI server for the web UI
web/         React + Vite UI
app.py       Streamlit UI
data/        synthetic catalogue, stock, customers, payments, sample orders
scripts/     data generator, evaluation, tests
config/      SIE model choices
```

## Licence

MIT. See [LICENSE](LICENSE).
