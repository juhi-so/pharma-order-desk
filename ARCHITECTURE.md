# Parcha: architecture and rules

This agent is a **pipeline with a person at the end of it**, not a free-running chatbot. Models do the parts that
need models (hearing a voice note, reading handwriting, ranking look-alike names, checking a reply is safe).
Everything that decides money or risk is plain code with written rules, and anything that commits money waits for the owner.

## The pipeline

```mermaid
flowchart LR
  B["Chemist on WhatsApp<br/>text · voice note · photo of a chit<br/>Hinglish or Marathi"] --> R
  R["1 Read<br/>SIE Whisper large-v3-turbo<br/>SIE LightOnOCR-3-4B"] --> P
  P["2 Parse<br/>Devanagari digits, number words,<br/>units, lines with no quantity"] --> M
  M["3 Match to catalogue<br/>fuzzy + prefix checks<br/>SIE Qwen3-Reranker-4B in the unsure band<br/>confidence score per line"] --> K
  K["4 Rules<br/>stock · 90-day shelf life · licence<br/>credit limit · overdue · value"] --> D
  D{"5 Decide<br/>hold > ask > high value > partial > accept<br/>offers: replacement, same-as-last-time"} --> G
  G["6 Reply + guard<br/>template in the buyer's language<br/>SIE gliguard-300M + local policy"]
  G -->|"question or hold: commits nothing"| B
  G -->|"commits money"| Q["7 Owner approval queue"]
  Q -->|approved| B
  MEM[("Memory<br/>order history · short forms per chemist<br/>SQLite desk.db")] <--> M
  MEM <--> D
  D --> L["8 Structured JSON + audit log"]
```

## What runs where

| Step | Module | Model or method | Why |
|---|---|---|---|
| Read a voice note | `desk/sie_io.py` | SIE `openai/whisper-large-v3-turbo` | The only speech model on SIE that covers Marathi |
| Read a photo | `desk/sie_io.py` | SIE `lightonai/LightOnOCR-3-4B` | Best of the OCR models tested on handwritten chits |
| Checks against habit | `desk/agent.py`, `desk/data.py` | History comparison | Flags a quantity far above the chemist's usual, and a repeat of an order queued in the last 24 hours |
| Owner digest | `desk/digest.py` | SQL over the records | Who needs attention, deliveries scheduled, names the agent keeps asking about |
| Delivery | `desk/delivery.py`, `desk/fulfil.py` | Route-day rules in `data/rules.json` | Picks the next van day for the city; invoice and confirmation written on approval |
| Payments | `desk/ledger.py` | SQLite ledger | Live balance = starting balance + invoices - payments; feeds the credit rules |
| Voice command | `desk/voice_cmd.py` | Fuzzy match of the spoken chemist name | "Apna Chemist ka order hai ..." sets the chemist; "... ne bees hazaar UPI se diye" proposes a payment; "kitna baaki hai" answers the balance; unsure means it asks; "approve" by voice is refused |
| Parse | `desk/parse.py` | Python | Deterministic; handles Hinglish, Marathi, Devanagari digits |
| Match | `desk/match.py` | Fuzzy match + SIE `Qwen/Qwen3-Reranker-4B` | Reranker only orders plausible candidates; it can never lower confidence or add a guess |
| Rules | `desk/rules.py`, `data/rules.json` | Python | Every outcome carries a plain-words reason |
| Decide | `desk/agent.py` | Python | One priority order, written down |
| Conversation | `desk/dialog.py` | Python | Reads "haan / nahi / 2 / the right name / skip" and re-runs the order |
| Reply | `desk/replies.py` | Templates (Hinglish, Marathi) | No free-text generation, so no invented prices or promises |
| Guard | `desk/sie_io.py` | SIE `fastino/gliguard-LLMGuardrails-300M` + regex policy | A reply that fails is not sent |
| Memory | `desk/data.py` | SQLite + JSON | History, approvals, per-chemist short forms |

If no SIE key is set, the screen says **offline** and uses fallback text; it never pretends a model ran.

## How a decision is made

1. **Hold** if any order-level rule fires: expired licence, an invoice over 30 days overdue, or outstanding plus this order above the credit limit. A hold commits nothing and explains why to the owner (never the figures to the buyer).
2. Otherwise **ask** if anything is unclear: a name between 0.40 and 0.85, a missing quantity, a replacement offer, or a "same as last time" waiting for a yes.
3. Otherwise **needs approval** if the order is above ₹15,000, **partial** if some lines are short or held, else **accept**.
4. Accept, partial, needs approval and any substitution wait in the owner's queue. Nothing is confirmed to the buyer before that.
5. When the owner **approves**: an invoice is raised for what actually ships, the delivery day is picked from the chemist's route, a confirmation is written in their language and guarded, and the chemist's balance goes up. Payments the owner records bring it back down, and a payment that clears an old overdue balance lifts the hold on the next order.

## The conversation

One question at a time, so a "haan" is never ambiguous. The buyer's answer is read as a yes or no, a number, a choice, a corrected name, or "skip", and the order is re-run from scratch with that answer. The order can also start from a **voice command**: the staff member says who the order is from ("Apna Chemist ka order hai, ...") and the agent works out the chemist, shows what it heard, and lets the person correct it before the order runs. A "yes" to a short form is remembered for **that chemist only**; a replacement is never shipped without the buyer's yes and the owner's approval.

## Memory and history

`data/desk.db` keeps every order, every message, each matched line with its confidence, the decision and the reasons, plus the owner's approvals. `data/past_orders.csv` is each chemist's purchase history (synthetic). History is shown to the owner as context ("Apna Chemist has ordered ORS Electral 4 times before") and powers "same as last time", but **it never makes the agent skip a question**.

## The rulebook

44 rules: 23 the agent applies alone, 7 need the buyer's confirmation, 10 need the owner, 4 are things it never does. Numbers come from `data/rules.json`. The same list is shown in the app under *Architecture & rules*.

### Reading

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R01 | Read text, voice notes and photos of chits. Voice and photo go through Superlinked SIE models (Whisper, LightOnOCR). If SIE is not reachable the screen says 'offline' and uses the fallback text; it never pretends a model ran. | **agent alone** | `desk/sie_io.py` |
| R02 | A line with no clear quantity is asked about, never guessed. | **buyer must confirm** | `desk/parse.py` |
| R23 | A spoken command can name the chemist ('Apna Chemist ka order hai ...'). It is used only when the name is heard clearly and clearly beats the next chemist; otherwise the person is asked to choose. | **agent alone** | `desk/voice_cmd.py` |

### Matching

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R03 | Match confidence 0.85 or higher is accepted automatically. | **agent alone** | `rules.json match.auto_accept_confidence` |
| R04 | Between 0.40 and 0.85 the agent asks 'did you mean X?'. It offers only plausible candidates, never filler. | **buyer must confirm** | `desk/match.py` |
| R05 | Below 0.40 the agent says the medicine was not found. It does not guess. | **buyer must confirm** | `rules.json match.no_match_below` |
| R06 | A name that is the start of another brand ('Pan 40' vs 'Pantop 40') is always asked about. | **buyer must confirm** | `desk/match.py` |
| R07 | A shared strength number ('150') never rescues a different brand name. | **agent alone** | `desk/match.py` |
| R08 | A short form becomes known only after a person confirms it, and only for that chemist. | **buyer must confirm** | `desk/data.py learn_alias` |
| R09 | Past orders are shown to the owner as context. They never make the agent skip a question. | **agent alone** | `desk/agent.py` |
| R36 | A near match is never auto-accepted when the first word of the brand differs (Montek is not Montair) or the buyer left out a variant letter (Glycomet 500 is not Glycomet 500 SR): the agent asks. | **agent alone** | `desk/match.py` |

### Business rules

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R10 | If the stock is short, fill what is there and backorder the rest. | **agent alone** | `desk/rules.py allocate` |
| R11 | A batch with fewer than 90 days of shelf life is not sold. | **agent alone** | `rules.json min_shelf_life_days` |
| R12 | An expired drug licence holds the whole order. A Schedule H1 drug needs a valid licence. | **agent alone** | `rules.json licence` |
| R13 | An invoice more than 30 days overdue holds the order. | **agent alone** | `rules.json credit` |
| R14 | Outstanding plus this order above the credit limit holds the order. | **agent alone** | `rules.json credit` |
| R15 | An order above ₹15,000 is flagged as priority for the owner. | **owner must approve** | `rules.json credit` |
| R34 | An order is flagged for priority review when a quantity is far above anything this chemist has bought (over 4x their highest, and 20 or more extra): likely a typo. | **owner must approve** | `desk/agent.py unusual` |
| R35 | An order with exactly the same lines as one waiting or confirmed for the same chemist in the last 24 hours is flagged as a possible duplicate. | **owner must approve** | `desk/data.py find_duplicate` |

### Offers

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R16 | A replacement for a line that cannot ship must have the same salt(s), strength and schedule, and must itself pass the stock and shelf-life rules. Never a controlled (H1/X) drug. | **agent alone** | `desk/rules.py find_substitute` |
| R17 | A replacement is offered, never shipped on its own: the buyer says yes, then the owner approves. | **buyer must confirm** | `desk/dialog.py` |
| R18 | 'Same as last time' shows the last order from history and asks first. It is never repeated unconfirmed. | **buyer must confirm** | `desk/agent.py` |

### Replies

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R19 | Reply in the buyer's language (Hinglish or Marathi), one question per message. | **agent alone** | `desk/replies.py` |
| R20 | Every reply passes a guard before it goes out: an SIE safety model plus local checks. A blocked reply is not sent. | **agent alone** | `desk/sie_io.py policy_check` |
| R21 | A reply never shows credit limit, outstanding or overdue figures. | **never** | `desk/sie_io.py LEAK` |
| R22 | A reply never says an order is confirmed or dispatched before the owner approves it. | **never** | `desk/sie_io.py COMMIT` |

### Human gate

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R24 | A spoken command can never approve an order or move money. 'Approve' by voice is refused; approval is a button the owner presses. | **never** | `desk/voice_cmd.py APPROVE` |
| R25 | Anything that commits money (accept, partial fill, high value, substitution) waits on the Orders screen for the owner's Confirm click. The only exception is the owner's own Autopilot setting, below. | **owner must approve** | `desk/orders.py confirm` |
| R26 | The final confirmation is always in English, with the exact catalogue name, the exact ID and the units, whether the order came as text, a voice note, a photo or a spoken command. | **agent alone** | `desk/orders.py confirmation_text` |
| R27 | A line the agent is unsure about (unclear name, no quantity, a replacement on offer) must be sorted out by the owner before Confirm works. The agent never picks for them. | **owner must approve** | `desk/orders.py confirm` |
| R28 | An order held by a credit or overdue rule can be confirmed only by the owner, with an extra 'confirm anyway'. An expired drug licence cannot be overridden at all. | **owner must approve** | `desk/orders.py confirm` |
| R33 | Holds and questions commit nothing, so they can go to the buyer straight away. | **agent alone** | `desk/agent.py` |

### Autopilot

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R29 | Autopilot is OFF until the owner switches it on. | **owner must approve** | `desk/orders.py settings` |
| R30 | When on, an order is confirmed without asking only if the chemist's last N orders (default 5) were confirmed by the owner with no edits and as clean accepts, and this order is a typed, clean accept under the value limit (default Rs 15,000), with no exact-match doubt, unusual quantity, possible duplicate, overdue balance or balance near the credit limit. | **owner must approve** | `desk/orders.py autopilot_ok` |
| R31 | Voice notes, photos and spoken commands are never auto-confirmed. | **never** | `desk/orders.py autopilot_ok` |
| R32 | Any edit, rejection or cancellation resets that chemist's trust count to zero. | **agent alone** | `desk/orders.py` |

### Delivery and payments

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R37 | Credit checks use the live balance: starting balance + invoices raised on approval - payments recorded. | **agent alone** | `desk/ledger.py live_customer` |
| R38 | On approval the agent picks the delivery day: the next day the van goes to the chemist's city, at least 1 day away (2 after the 14:00 cut-off), never a Sunday. | **agent alone** | `desk/delivery.py` |
| R39 | On approval an invoice is raised for what actually ships (short or held lines are not billed), due 30 days after delivery. | **agent alone** | `desk/fulfil.py` |
| R40 | The confirmation to the chemist is written only after approval, in their language, through the guard. It gives the delivery day and no amounts. | **agent alone** | `desk/fulfil.py` |
| R41 | A payment is recorded only when the owner confirms it, typed or spoken then confirmed with a button. It lowers the balance; no real money moves. | **owner must approve** | `desk/ledger.py record_payment` |
| R42 | An overdue flag clears only when recorded payments cover the old balance. | **agent alone** | `desk/ledger.py balance` |
| R43 | Payment reminders are drafted for the owner to send. The agent never sends them. | **owner must approve** | `desk/replies.py reminder` |

### Audit

| # | Rule | Who acts | Where it lives |
|---|---|---|---|
| R44 | Every order, message, matched line with its confidence, decision and reason is stored, and every order produces structured JSON. | **agent alone** | `desk/data.py save_conversation` |

## Where it is weak

- **Marathi voice notes:** Whisper hears Marathi medicine names poorly (for example "पैंटॉप चालेश" for "Pantop 40"). No other SIE speech model covers Marathi. The agent ends these orders as questions; it did not accept any of them wrongly.
- **Very messy handwriting:** names such as "Any 625" or "Glyro 48" are too far from the catalogue to match safely, so the agent asks.
- **Substitutes** are judged on a simplified, synthetic catalogue (same salts, strength and schedule). A real deployment needs the distributor's own composition data.
- **All data is synthetic.** No real chemists, licences, stock or prices.
- **No live WhatsApp connection.** The same pipeline would sit behind the WhatsApp Business Cloud API; here the chat screen stands in for it.

## Tests

| Script | Checks |
|---|---|
| `scripts/evaluate.py [--live]` | Every labelled sample order: decision, matched lines, guard |
| `scripts/test_learning.py` | Short forms are learned per chemist, do not leak, can be forgotten |
| `scripts/test_dialog.py` | The buyer conversation: yes, no, choose, correct, skip, missing quantity, Marathi |
| `scripts/test_history.py` | Everything is logged, filters work, approved orders become history |
| `scripts/stress_test.py` | Hundreds of messy synthetic orders (typos, truncations, unknown brands, missing quantities): wrong accepts must be zero |
| `scripts/test_money.py` | Delivery days, payments lift credit holds, invoices bill only what ships, spoken payments |
| `scripts/test_voice.py` | Chemist named by voice: found, asked when unsure, never approves money, rules still apply |
| `scripts/test_features.py` | Substitute and repeat-order rules, safety limits, rulebook matches the code |
