"""Try several SIE OCR models on your handwritten chits and show what each one reads.

    python scripts/compare_ocr.py                       # O07, O10, O13 with the default model list
    python scripts/compare_ocr.py O07 --models lightonai/LightOnOCR-3-4B zai-org/GLM-OCR

Each model is a separate cold start on SIE Serverless, so the first call per model can take a
minute or two and uses a little credit. Compare the text, then set the winner in config/models.json
(or SIE_OCR_MODEL in .env).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk import data as D  # noqa: E402
from desk.parse import flatten_ocr, parse_lines  # noqa: E402
from desk.sie_io import SIE  # noqa: E402

DEFAULT = ["lightonai/LightOnOCR-3-4B", "lightonai/LightOnOCR-2-1B", "zai-org/GLM-OCR"]
ap = argparse.ArgumentParser()
ap.add_argument("orders", nargs="*", default=["O07", "O10", "O13"])
ap.add_argument("--models", nargs="*", default=DEFAULT)
args = ap.parse_args()

sie = SIE()
if not sie.live:
    sys.exit(f"SIE is not live. Check SIE_API_KEY in .env. {sie.last_error or ''}")
for oid in args.orders:
    img = D.DATA / "orders" / "photos" / f"{oid}.jpg"
    if not img.exists():
        print(f"\n{oid}: no photo at {img}")
        continue
    print(f"\n==================== {oid} ====================")
    for m in args.models:
        text, src = sie.ocr(img, model=m)
        print(f"\n--- {m}")
        if not text:
            print(f"(no result) {sie.last_error or ''}")
            continue
        flat = flatten_ocr(text).strip()
        print(flat)
        lines = parse_lines(text)
        print(f"-> {len(lines)} lines: " + "; ".join(f"{l['name']} x{l['qty']}" for l in lines))
