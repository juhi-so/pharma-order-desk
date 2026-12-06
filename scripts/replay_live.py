"""Replay what SIE really returned (tests/live_outputs.json) through the rest of the pipeline.

    python scripts/replay_live.py          # summary
    python scripts/replay_live.py -v       # per line detail

No SIE call, no key. This is how we measure fixes to parsing and matching against real
speech-to-text and OCR output, including its mistakes.
"""
import json
import sys
from pathlib import Path

import os
import tempfile

# Score on a clean slate: orders you approved and payments you recorded in the app must not change the result.
os.environ.setdefault("DESK_DB_PATH", str(Path(tempfile.mkdtemp()) / "eval.db"))
os.environ.setdefault("DESK_LEARNED_PATH", str(Path(tempfile.mkdtemp()) / "learned.json"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk.agent import get_data, process  # noqa: E402

verbose = "-v" in sys.argv
d = get_data()
fx = json.loads((Path(__file__).resolve().parent.parent / "tests" / "live_outputs.json").read_text(encoding="utf-8"))
ok_dec = ok_lines = 0
tot_exp = tot_right = tot_wrong = tot_top = tot_unres = 0
for oid, text in fx.items():
    o = next(x for x in d["orders"] if x["order_id"] == oid)
    r = process(dict(o, channel="text", raw=text))
    got = sorted((l["match"]["sku"], l["qty"]) for l in r["lines"] if l["match"]["status"] == "matched")
    exp = sorted(map(tuple, o["expected"]["lines"]))
    dec = r["decision"] == o["expected"]["decision"]
    ok_dec += dec
    right = set(got) & set(exp)
    wrong = set(got) - set(exp)
    exp_skus = {k for k, _ in exp}
    unres = [l for l in r["lines"] if l["match"]["status"] != "matched"]
    top_ok = sum(1 for l in unres if l["match"]["alternatives"] and l["match"]["alternatives"][0]["sku"] in exp_skus
                 and l["match"]["status"] == "ask")
    tot_exp += len(exp); tot_right += len(right); tot_wrong += len(wrong)
    tot_unres += len(unres); tot_top += top_ok
    ok_lines += got == exp
    print(f"{oid} expected {o['expected']['decision']:15} got {r['decision']:15} "
          f"lines matched {len(got)}/{len(exp)}  parsed {len(r['lines'])}")
    if verbose:
        for l in r["lines"]:
            alts = ", ".join(f"{a['brand']} {a['score']}" for a in l["match"]["alternatives"][:2])
            print(f"     {l['query']!r:34} qty {str(l['qty']):<5} {l['match']['status']:9} {l['match']['confidence']:<5} [{alts}]")
print(f"\nOf {tot_exp} expected lines: {tot_right} accepted correctly, {tot_wrong} accepted WRONGLY, "
      f"{tot_unres} sent to the buyer as questions ({tot_top} of those had the right medicine as top suggestion).")
print(f"Decisions right {ok_dec}/{len(fx)}   Line sets exact {ok_lines}/{len(fx)}")
