# Demo inputs: paste-ready, with what you should see

Run `python scripts/demo_setup.py` first (stop the app before, start it after). It empties the order book,
forgets learned short forms, then loads 12 confirmed orders, their invoices and delivery slots, and 4 payments,
so Orders, Invoices, Deliveries, Payments & dues and Business overview are not empty. Shree Sai Medical starts
with 5 clean confirmations in a row so Autopilot can be shown in one step.

The five cases below are also the sample orders in the app (pick them from the **Demo** list on **Add an
order**). They work offline from the written text; voice and photo need SIE live.

| # | Case | Store | Input | Language |
|---|------|-------|-------|----------|
| 1 | Messy match | Vardhaman Medical Stores | photo `data/orders/photos/O13.jpg` | Hinglish |
| 2 | Ask instead of guessing | Apna Chemist | photo `data/orders/photos/O07.jpg` | Hinglish |
| 3 | Rule hold | Janseva Pharmacy | text (below) | Marathi |
| 4 | Speak it, then confirm | Apna Chemist | say it (below) | Hinglish |
| 5 | Voice note, safe failure | Gajanan Medicals | `data/orders/audio/O05.m4a` | Marathi |

## Case 1: messy match (photo, O13)

Chit: `Aug 625 - 5 / Azee - 10 / Panto 40 - 10 / Cetzine - 15 / Glyco GP - 10`

Expect: Augmentin 625 x 5, Azithral 500 x 10, Pantop 40 x 10, Cetzine x 15 are matched, each with its
confidence. **Glyco GP** is matched to Glycomet GP 2 at only 0.71, so it is a question, not an order line:
the owner picks it. Decision: ask. (Live OCR may read the handwriting differently, for example "Amy 625" or
"Azu": the agent then suggests Augmentin 625 and Azithral 500 first and asks. Say that is the point.)

If the photo misreads badly, paste the same lines as text; the matching is identical.

## Case 2: ask instead of guessing (photo, O07)

Chit: `Combiflam 50 / Volini gel 10 / Electrol 20 / Amlokind 5 - 15 / Digene gel 12`

Expect: Electrol is **not** put in the order (ORS Electral at 0.77, below 0.85): red line, no ID, Confirm
disabled until you pick ORS Electral. Digene gel only has a batch that expires in 45 days (rule: 90), so it
offers a same-salt replacement. Apna Chemist also has an invoice 5 days overdue: shown as a reason, no hold.

## Case 3: rule hold (text, Marathi, O08)

Store: Janseva Pharmacy. Paste:

    Alprax 0.25 che 10 patte ani Rantac 150 che 20 patte pathva

(The sample uses Devanagari; either works. Use the sample from the Demo list if you want the exact text.)

Expect: red **on hold**. Reasons: drug licence expired 2026-11-30 plus a Schedule H1 drug (cannot be overridden),
and an invoice 41 days overdue. Confirm is disabled. The drafted message to the store is in Marathi, asks for
the renewed licence, mentions no figures, and the guard passed.

## Case 4: speak the order, then run the money side

Say (or type in the box): `Apna Chemist ka order hai. Dolo 650 ke bees patte aur Pantop 40 ke das patte.`

Expect: store found (Apna Chemist), order text `Dolo 650 ke bees patte aur Pantop 40 ke das patte`, two clean
lines (Dolo 650 x 20, Pantop 40 x 10). Confirm. Delivery day comes from the city route.

Then say `approve kar do`: refused, "Approving an order is done with the button."
Then say `Apna Chemist ne bees hazaar UPI se diye`: proposes a payment of 20,000; press **Record payment**.
Then say `Om Chemist ka kitna baaki hai`: reads the balance.

More sentences that work (all give a checklist you can confirm):

    Gajanan Store have ordered 5 ORS packets and 40 Pantop strips
    In Samarth Medical, we need twenty strips of Dolo 650 and ten packets of Pantop 40
    Vardhaman ordered Telma 40 ke 15 patte, Azee 500 ke 5 patte
    Lifeline Pharma Dolo 650, 20 strips, Becosules, 10 strips
    Shree Sai ka order: Dolo 650 - 30, Cetzine - 10

## Case 5: Marathi voice note (O05)

Store Gajanan Medicals, upload `O05.m4a`. Expect: Dolo 650 x 20, Pantop 40 x 10, Cetzine x 5. If Whisper garbles
a medicine name, the agent asks. Say: "It asks instead of ordering something wrong."

## Closing extras (each takes under a minute)

- **Same as last time** (Apna Chemist, text): `Pichli baar jaisa hi bhej do`. It shows the last order's lines
  (Amlokind 5, Combiflam, ORS Electral, Digene Gel) and asks first. Digene Gel cannot ship (45-day batch).
- **Credit hold** (Om Chemist & Druggist): `Augmentin 625 ke 30 patte, Azithral 500 ke 20 patte`. Outstanding
  246,000 plus this order is above the 250,000 limit: on hold, with reasons. The owner may confirm anyway.
- **High value** (Lifeline Pharma Agency, photo O10): 19,395 is above 15,000: marked priority for the owner.
- **Not in catalogue** (Shree Sai Medical): `Zinetac 150 10 patte, Dolo 650 10 patte`. Zinetac is "no match",
  said plainly, not guessed. Dolo 650 goes through.
- **Autopilot**: **Orders**, switch Autopilot on (needs 5 clean confirmations in a row). Shree Sai Medical
  already has 5. Paste `Dolo 650 ke 21 patte, Cetzine 11 patte` for Shree Sai: it is confirmed without
  asking, and appears in Orders marked "by autopilot". Then edit a quantity on the next Shree Sai order:
  the count resets to 0.
- **Priority review**: `Combiflam 500 patte` for Apna Chemist: far above what they usually buy and worth 17,500, above
  the 15,000 limit, so it goes to the owner as a priority.
- **Business overview**, **Invoices** (open and print one, export CSV), **Medicines & stores**, **Activity log**,
  **How it decides** (44 rules).
- Terminal: `python scripts/stress_test.py` (zero wrong accepts) and `python scripts/test_permutations.py`
  (about 17,000 ways of phrasing an order).
