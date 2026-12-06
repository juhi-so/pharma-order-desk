# Demo script (about 4 minutes)

Five cases, three input formats (text, voice, photo), two languages (Hinglish, Marathi). The first four lines of the README are the pitch; this is what to show.

Before recording: stop the app, run `python scripts/demo_setup.py` (empties the order book, forgets learned short forms, loads 12 confirmed orders, invoices, delivery slots and 4 payments so every page has data), set `SIE_API_KEY` in `.env`, then start the app (`run_app.bat` or `npm run dev`). The header should say **SIE live**. Paste-ready inputs for every case, with what you should see, are in [data/demo/DEMO_INPUTS.md](data/demo/DEMO_INPUTS.md).

Use the web app. The pages are **Add an order**, **Orders**, **Deliveries** and **Payments & dues**.

## Opening (20 seconds)

"A pharma distributor gets over a hundred orders a day on WhatsApp, as text, voice notes and photos of handwritten chits. Someone retypes each one and checks credit from memory. This is Parcha, named after the chit chemists send. It does the reading, matching and rule checks, shows the owner a clean English checklist, and the owner confirms with one click. Anything that commits money waits for that click."

## Case 1: Messy match, photo, Hinglish (O13, Vardhaman Medical Stores)

On **Add an order** choose **Photo**, pick the store, upload the chit: *Aug 625, Azee, Panto 40, Cetzine, Glyco GP*.

Press **Read the order**. The checklist pop-up shows the matched lines with exact name, ID and units, and confidence next to each. "Azee" is Azithral 500, "Aug 625" is Augmentin 625, "Panto 40" is Pantop 40, each with its confidence. "Glyco GP" is only 0.71 to Glycomet GP 2, so the agent asks the owner to pick it instead of putting it in the order. Point at the confidence column and at the reasons.

Say: "These are the chemist's own short forms. It matched them, and it shows how sure it is."

(If the live OCR misreads this handwriting, paste the same lines as text; the matching is identical. Say so.)

## Case 2: Ask instead of guessing, photo, Hinglish (O07, Apna Chemist)

Upload the chit: *Combiflam 50, Volini gel 10, Electrol 20, Amlokind 5 - 15, Digene gel 12*.

Show: "Electrol" matched ORS Electral at only 0.77. The agent does **not** put it in the order. The line is flagged red, with no ID, and **Confirm is disabled**. Pick ORS Electral from the list and press **Use this**; the short form is remembered for this store only.

Next, Digene gel only has a batch expiring in 45 days (rule: at least 90). The checklist offers a same-salt replacement, Gelusil. Press **Use replacement** (or **Leave it out**).

Press **Confirm order**. Show the final English confirmation: exact names, IDs, units, delivery day and due date.

Say: "It never picked a medicine for me and never swapped one without my click."

## Case 3: Rule hold, text, Marathi (O08, Janseva Pharmacy)

Choose **Text**, store Janseva Pharmacy, paste the Marathi order: *Alprax 0.25 ... Rantac 150 ...*

Show: the red **on hold** box. Reasons: drug licence expired on 2026-11-30, the order includes a Schedule H1 drug, and an invoice is 41 days overdue. The Confirm button is disabled. Open "Optional: message to send the store": it is in Marathi, asks for the renewed licence, with no figures and nothing about the debt, and shows the guard passed.

Say: "Rules decide this, not the model. The owner sees why in plain words; the chemist gets a polite message in Marathi."

## Case 4: Speak the order, then run the money side, Hinglish

On **Add an order** choose **Say it**, press Record and say: "Apna Chemist ka order hai. Dolo 650 ke bees patte aur Pantop 40 ke das patte." (No microphone? Type the sentence in the box.)

Show: what it heard, the store it picked with its confidence, the order text with the "this order is from ..." part taken out. Press **Read the order**, check the English checklist, press **Confirm order**. Show the delivery day (from the city's route) and the invoice. Open **Orders** and **Deliveries**: the order is there.

Then say "approve kar do". It refuses: "Approving an order is done with the button, not by voice."

Say: "Voice can tell the agent who the order is from. It can never move money."

Then say "Apna Chemist ne bees hazaar UPI se diye". It proposes the payment; press **Record payment**. Open **Payments & dues** to show the balance fall, and say "Om Chemist ka kitna baaki hai" to hear the balance.

## Case 5: Marathi voice note, safe failure (O05)

Choose **Voice note**, upload the Marathi note (or pick the **Demo** O05). If Whisper hears the medicine names correctly, it is accepted. If it garbles one ("पैंटॉप" for Pantop), the agent asks instead of ordering something wrong.

Say: "Whisper is the only speech model on SIE that covers Marathi, and medicine names are hard for it. When it is unsure the agent asks. In my live runs it never accepted a wrong order."

## Closing (30 seconds)

- Show the **same as last time** case (O15): "Pichli baar jaisa hi bhej do". It shows last order's lines and asks first.
- Show **Invoices**: the invoice raised a minute ago, **Open and print**, and **Export CSV**. Then **Medicines & stores**: stock, batches, expiry, each store's licence and credit standing.
- Show **Business overview**: sales by month, who owes what, what is running low. Say: "The history is sample data for the demo, labelled on screen; the orders we confirmed a minute ago are already in it."
- Show the **Activity log** page: every conversation, confidence and decision logged, and the chemist's usual items.
- Show **How it decides**: 44 rules, each tagged with who acts: the agent alone, the buyer, the owner, or never.

"Models read and rank. Code decides. The owner approves money. Nothing is guessed."

- Show the **stress test**: `python scripts/stress_test.py`. 400 messy orders, zero wrong accepts.
- On **Orders**, show **Needs your attention today**, then switch **Autopilot** on, with the count set to 2: confirm two clean typed orders from the same store without editing, and the third is confirmed by autopilot. Edit the next one and show the count go back to zero. Say: "It earns trust and loses it."
- Type "Combiflam 500 patte" for Apna Chemist: it goes to **Priority review** because they never buy more than about 75.

## If something fails live

- No SIE key or network: the header says **offline**; text cases still work and are identical to the evaluation.
- Photo misread: paste the lines as text.
- Voice garbled: say so; that is the point of case 5.
