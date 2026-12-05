# Pharma Order Desk Agent

An agent for Indian pharma distributors that turns WhatsApp orders (Hinglish and Marathi text, voice notes, photos of handwritten chits) into structured, credit-checked orders ready for a person to approve.

- **Workflow:** A pharma wholesale distributor receives 100+ orders a day from chemists over WhatsApp. A staff member retypes each one, matches medicine names to stock, checks credit and replies. Rules about credit, expiry and licences live in the owner's head.
- **Input:** Hinglish text, Marathi voice notes and photos of handwritten order chits, plus a catalogue, customer list and payment history.
- **Action:** Extracts structured order lines, matches each to a catalogue SKU with a confidence score, checks stock, batch expiry, credit limit and overdue payments, then accepts, partly fills, holds or asks. Replies in the chemist's language after a guard check. Anything that commits money waits for human approval. Produces JSON for every order.
- **Proof:** A demo of five cases across three input formats and two languages, including one messy match, one case where the agent asks instead of guessing, and one case held back by a rule. Evaluation against labelled sample orders in `data/orders/`.

Superlinked has permission to republish this project as an example.

## Status

Built for Infer-a-thon with Superlinked (Track 1). Working end to end on written text; voice and photo go through SIE once `SIE_API_KEY` is set.

| Step | What runs it |
|---|---|
| Voice note to text | SIE `openai/whisper-large-v3-turbo` |
| Handwritten chit or PDF to text | SIE `lightonai/LightOnOCR-2-1B` |
| Pull out lines and quantities | Python parser for Hinglish and Marathi (Devanagari digits, number words, "patte") |
| Match to catalogue with confidence | Fuzzy match with prefix-clash check, SIE reranker `Qwen/Qwen3-Reranker-4B` in the uncertain band |
| Stock, expiry, licence, credit rules | Plain Python, thresholds in `data/rules.json` |
| Reply in the buyer's language | Templates in Hinglish and Marathi |
| Guard before sending | SIE `fastino/gliguard-LLMGuardrails-300M` plus a local policy check |
| Money commitments | Wait in the owner approval queue (SQLite) |

## Run

```bash
python scripts/generate_data.py      # rebuild synthetic data
python scripts/evaluate.py           # 10 labelled orders; add --live to use SIE
streamlit run app.py                 # demo with approval queue
```

Offline, on the written text of the thirteen sample orders (including shorthand names like "Azee" and "Aug 625"): 13 of 13 decisions and 13 of 13 line sets match the labels. That run does not exercise the voice or photo models. Record the live number after running with `--live`.

## Learning short forms

Chemists write their own abbreviations ("Azee", "Aug 625", "Glyco GP"). Known short forms live in the catalogue alias list. When the agent meets one it does not know, it asks. Once the owner confirms what it means, the short form is saved for that chemist only and the agent stops asking. Learning is per chemist because the same abbreviation can mean different things in different shops. `python scripts/test_learning.py` checks this, including that it does not leak to other chemists and can be forgotten.

## Where it is weak

- Matching Devanagari medicine names is looser than Latin ones; those cases are asked about, not auto-accepted.
- Messy lines with no quantity or unit are skipped, not guessed.
- All data is synthetic. No real customers, licences or prices.

## Licence

MIT. See `LICENSE`.
