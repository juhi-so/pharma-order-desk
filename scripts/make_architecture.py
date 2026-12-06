"""Write ARCHITECTURE.md. The rulebook table is read from desk/rulebook.py, so the document cannot drift
from what the code enforces.

    python scripts/make_architecture.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from desk.agent import get_data  # noqa: E402
from desk.rulebook import rulebook  # noqa: E402

rules = get_data()["rules"]
rows = rulebook(rules)
areas = list(dict.fromkeys(r["area"] for r in rows))
table = []
for a in areas:
    table.append(f"\n### {a}\n\n| # | Rule | Who acts | Where it lives |\n|---|---|---|---|")
    for r in rows:
        if r["area"] == a:
            table.append(f"| {r['id']} | {r['rule']} | **{r['who']}** | `{r['source']}` |")
rule_table = "\n".join(table)
counts = {w: sum(1 for r in rows if r["who"] == w) for w in dict.fromkeys(r["who"] for r in rows)}

doc = f"""# Parcha: architecture and rules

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
  D{{"5 Decide<br/>hold > ask > high value > partial > accept<br/>offers: replacement, same-as-last-time"}} --> G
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
2. Otherwise **ask** if anything is unclear: a name between {rules['match']['no_match_below']:.2f} and {rules['match']['auto_accept_confidence']:.2f}, a missing quantity, a replacement offer, or a "same as last time" waiting for a yes.
3. Otherwise **needs approval** if the order is above ₹{rules['credit']['needs_approval_if_order_value_gt']:,}, **partial** if some lines are short or held, else **accept**.
4. Accept, partial, needs approval and any substitution wait in the owner's queue. Nothing is confirmed to the buyer before that.
5. When the owner **approves**: an invoice is raised for what actually ships, the delivery day is picked from the chemist's route, a confirmation is written in their language and guarded, and the chemist's balance goes up. Payments the owner records bring it back down, and a payment that clears an old overdue balance lifts the hold on the next order.

## The conversation

One question at a time, so a "haan" is never ambiguous. The buyer's answer is read as a yes or no, a number, a choice, a corrected name, or "skip", and the order is re-run from scratch with that answer. The order can also start from a **voice command**: the staff member says who the order is from ("Apna Chemist ka order hai, ...") and the agent works out the chemist, shows what it heard, and lets the person correct it before the order runs. A "yes" to a short form is remembered for **that chemist only**; a replacement is never shipped without the buyer's yes and the owner's approval.

## Memory and history

`data/desk.db` keeps every order, every message, each matched line with its confidence, the decision and the reasons, plus the owner's approvals. `data/past_orders.csv` is each chemist's purchase history (synthetic). History is shown to the owner as context ("Apna Chemist has ordered ORS Electral 4 times before") and powers "same as last time", but **it never makes the agent skip a question**.

## The rulebook

{len(rows)} rules: {counts.get('agent alone', 0)} the agent applies alone, {counts.get('buyer must confirm', 0)} need the buyer's confirmation, {counts.get('owner must approve', 0)} need the owner, {counts.get('never', 0)} are things it never does. Numbers come from `data/rules.json`. The same list is shown in the app under *Architecture & rules*.
{rule_table}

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
"""
(ROOT / "ARCHITECTURE.md").write_text(doc, encoding="utf-8")
print(f"ARCHITECTURE.md written ({len(doc.splitlines())} lines, {len(rows)} rules)")
