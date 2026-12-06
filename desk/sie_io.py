"""Thin wrapper around Superlinked SIE.

Every call records whether it ran on SIE ("sie") or on the local fallback
("offline"), so the demo never pretends a model ran when it did not. With no
SIE_API_KEY the wrapper stays offline and the rest of the pipeline still runs.
"""
import json
import os
import re
from pathlib import Path

from .data import ROOT

MODELS = json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
if os.environ.get("SIE_OCR_MODEL"):
    MODELS["ocr"] = os.environ["SIE_OCR_MODEL"]


def _load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


class SIE:
    def __init__(self, force_offline=False):
        _load_env()
        self.client = None
        self.last_error = None
        key = os.environ.get("SIE_API_KEY", "").strip()
        base = os.environ.get("SIE_BASE_URL", "").strip() or "https://api.superlinked.com"
        if force_offline or not (key or os.environ.get("SIE_BASE_URL")):
            return
        try:
            from sie_sdk import SIEClient
            self.client = SIEClient(api_key=key or None, base_url=base, timeout_s=300)
        except Exception as e:  # SDK missing or bad config
            self.last_error = f"{type(e).__name__}: {e}"

    @property
    def live(self):
        return self.client is not None

    def _item(self, **kw):
        from sie_sdk.types import Item
        return Item(**kw)

    # --------------------------------------------------------- speech to text
    def transcribe(self, audio_path, language=None, hint=None):
        """Return (text, source). text is None when SIE is not available.

        hint: words that may be spoken. Whisper treats it as "the transcript before this audio", which makes it far
        more likely to spell medicine and store names the way the catalogue does. Built from the catalogue by default.
        """
        if not self.live or not audio_path or not Path(audio_path).exists():
            return None, "offline"
        hint = speech_hint() if hint is None else hint
        try:
            p = Path(audio_path)
            audio = {"data": p.read_bytes(), "format": p.suffix.lstrip(".").lower()}
            opts = {"timestamp_granularities": ["segment"], **({"language": language} if language else {})}
            item = self._item(id=p.stem, audio=audio)

            def run(with_hint):
                if with_hint:
                    r = self.client.extract(MODELS["transcribe"], item, instruction=with_hint, options=opts,
                                            provision_timeout_s=600)
                else:
                    r = self.client.extract(MODELS["transcribe"], item, options=opts, provision_timeout_s=600)
                data = r.get("data") or {}
                segs = data.get("segments")
                t = " ".join(s.get("text", "").strip() for s in segs) if segs else data.get("text")
                if not t:
                    t = " ".join(e.get("text", "") for e in (r.get("entities") or []))
                return (t or "").strip()

            text = ""
            if hint:
                try:
                    text = run(hint)
                except Exception as e:  # the hint is a bonus; never lose the transcript because of it
                    self.last_error = f"transcribe hint ignored: {type(e).__name__}: {e}"
            if not text or looping(text):
                # a hint can make the speech model repeat itself ("Pantop 40, Pantop 40, ..."): hear it again without
                if text:
                    self.last_error = "transcribe hint dropped: the transcript was repeating itself"
                text = run(None)
            return (collapse_repeats(text) or None), "sie"
        except Exception as e:
            self.last_error = f"transcribe: {type(e).__name__}: {e}"
            return None, "offline"

    # ------------------------------------------------------------ photo to text
    def ocr(self, image_path, model=None):
        """Return (markdown text, source)."""
        if not self.live or not image_path or not Path(image_path).exists():
            return None, "offline"
        try:
            p = Path(image_path)
            r = self.client.extract(model or MODELS["ocr"], self._item(id=p.stem, images=[p.read_bytes()]),
                                    provision_timeout_s=600)
            for e in r.get("entities") or []:
                if e.get("label") == "markdown":
                    return str(e.get("text", "")).strip(), "sie"
            return None, "offline"
        except Exception as e:
            self.last_error = f"ocr: {type(e).__name__}: {e}"
            return None, "offline"

    # ---------------------------------------------------------------- rerank
    def rerank(self, query, candidates):
        """Score candidate texts against a messy query. Returns list of floats or None."""
        if not self.live or not candidates:
            return None
        try:
            from sie_sdk.types import Item
            r = self.client.score(MODELS["rerank"], Item(text=query),
                                  [Item(text=c) for c in candidates], provision_timeout_s=600)
            scores = [0.0] * len(candidates)
            for s in r["scores"]:
                idx = int(str(s["item_id"]).split("-")[-1])
                scores[idx] = float(s["score"])
            return scores
        except Exception as e:
            self.last_error = f"rerank: {type(e).__name__}: {e}"
            return None

    # ----------------------------------------------------------------- guard
    def guard(self, text):
        """Return dict(verdict, unsafe_score, source)."""
        if not self.live:
            return dict(verdict="safe", unsafe_score=None, source="offline")
        try:
            r = self.client.extract(MODELS["guard"], {"text": text}, labels=["safe", "unsafe"],
                                    provision_timeout_s=600)
            scores = {c["label"]: c["score"] for c in r.get("classifications") or []}
            unsafe = scores.get("unsafe", 0.0)
            verdict = "unsafe" if unsafe > scores.get("safe", 0.0) else "safe"
            return dict(verdict=verdict, unsafe_score=round(float(unsafe), 4),
                        safe_score=round(float(scores.get("safe", 0.0)), 4), source="sie")
        except Exception as e:
            self.last_error = f"guard: {type(e).__name__}: {e}"
            return dict(verdict="safe", unsafe_score=None, source="offline")


# --------------------------------------------------------- local policy check
LEAK = re.compile(r"credit\s*limit|outstanding|overdue|उधारी|मर्यादा|baaki\s+rakam|(?:₹|rs\.?)\s*\d[\d,.]{3,}", re.I)
COMMIT = re.compile(r"confirm(ed)?\s+ho\s+gaya|पक्का\s+झाला|payment\s+received|dispatch\s+ho\s+gaya", re.I)


def policy_check(reply, decision, kind="order"):
    """Rules every outgoing message must pass, whatever the model says.

    kind "order": a reply while an order is still being handled (no figures, no commitment).
    kind "confirmation": sent after the owner approved, so it may say the order is confirmed; still no figures.
    kind "reminder": a payment reminder to that chemist about their own dues, so figures are allowed.
    """
    problems = []
    if kind != "reminder" and LEAK.search(reply):
        problems.append("reveals credit or account figures")
    if kind == "order" and COMMIT.search(reply):
        problems.append("commits to an order that is not approved")
    return problems


_HINT = None


def looping(text):
    """True when a transcript is the speech model repeating itself, not a person speaking."""
    t = (text or "").strip()
    if len(t) < 60:
        return False
    pieces = [re.sub(r"\W+", " ", x).strip().lower() for x in re.split(r"[,.;।\n]+", t)]
    pieces = [x for x in pieces if x]
    if pieces and max(pieces.count(x) for x in set(pieces)) >= 4:
        return True
    import zlib
    return len(zlib.compress(t.encode("utf-8"))) / max(1, len(t.encode("utf-8"))) < 0.25


def collapse_repeats(text):
    """Keep one copy of a phrase the speech model repeated three or more times in a row."""
    t = (text or "").strip()
    for _ in range(3):
        n = re.sub(r"(\b.{4,80}?)(?:[,.;\s]+\1(?![\w])){2,}", r"\1", t, flags=re.S | re.I)
        if n == t:
            break
        t = n
    return t


def speech_hint():
    """A short Hinglish sentence using real brand and store names, to steer the speech model's spelling.
    Kept short: a long list of names makes the model repeat itself."""
    global _HINT
    if _HINT is None:
        try:
            from . import data as D
            d = D.load()
            brands = [v["brand"] for v in d["catalogue"].values()]
            store = next(iter(d["customers"].values()))["name"]
            _HINT = f"{store} ka order: {brands[0]} ke bees patte, {brands[2] if len(brands) > 2 else brands[0]} ke paanch patte."
        except Exception:
            _HINT = ""
    return _HINT
