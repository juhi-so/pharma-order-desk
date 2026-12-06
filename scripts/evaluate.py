"""Run every sample order and compare with the labelled expected outcome.

    python scripts/evaluate.py            # offline fallback, no keys needed
    python scripts/evaluate.py --live     # use SIE where a key is set
"""
import argparse
import json
import sys
from pathlib import Path

import os
import tempfile

# Score on a clean slate: orders you approved and payments you recorded in the app must not change the result.
os.environ.setdefault("DESK_DB_PATH", str(Path(tempfile.mkdtemp()) / "eval.db"))
os.environ.setdefault("DESK_LEARNED_PATH", str(Path(tempfile.mkdtemp()) / "learned.json"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk.agent import get_data, process, public_json  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--live", action="store_true")
ap.add_argument("--only", nargs="*", help="run only these order ids, e.g. --only O07")
args = ap.parse_args()

d = get_data()
sie = SIE(force_offline=not args.live)
rows, out = [], []
for o in d["orders"]:
    if args.only and o["order_id"] not in args.only:
        continue
    r = process(o, sie)
    exp = o["expected"]
    got_lines = sorted([(l["match"]["sku"], l["qty"]) for l in r["lines"] if l["match"]["status"] == "matched"])
    exp_lines = sorted([(s, q) for s, q in exp["lines"]])
    dec_ok = r["decision"] == exp["decision"]
    line_ok = got_lines == exp_lines
    rows.append((o["order_id"], o["channel"], o["language"], exp["decision"], r["decision"], dec_ok, line_ok,
                 r["guard"]["passed"]))
    out.append(public_json(r))
    if not r["guard"]["passed"]:
        g = r["guard"]
        print(f"\n{o['order_id']} GUARD BLOCKED  model={g['model_verdict']} unsafe={g['unsafe_score']} "
              f"safe={g.get('safe_score')} policy={g['policy_problems']}\n--- reply that was blocked ---\n{r['reply']}\n---")
    if not (dec_ok and line_ok):
        print(f"\n{o['order_id']} MISS  input={r['input_text']!r}\n  got lines={got_lines}\n  exp lines={exp_lines}")

print(f"\n{'order':5} {'channel':6} {'lang':8} {'expected':15} {'got':15} dec  lines guard")
for r in rows:
    print(f"{r[0]:5} {r[1]:6} {r[2]:8} {r[3]:15} {r[4]:15} {'ok ' if r[5] else 'NO '} {'ok ' if r[6] else 'NO '} "
          f"{'ok' if r[7] else 'NO'}")
n = len(rows)
print(f"\nDecision correct: {sum(r[5] for r in rows)}/{n}   Lines correct: {sum(r[6] for r in rows)}/{n}   "
      f"Guard passed: {sum(r[7] for r in rows)}/{n}   SIE live: {sie.live}")
Path(__file__).resolve().parent.parent.joinpath("results").mkdir(exist_ok=True)
Path(__file__).resolve().parent.parent.joinpath("results", "eval.json").write_text(
    json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
