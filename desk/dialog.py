"""A conversation with the buyer: the agent asks, the buyer answers, the order moves on.

One question is open at a time: the first order line that is unclear (a name the agent is not
sure of, a name it cannot find, or a missing quantity). The buyer's reply is read as:

  yes / no            "haan", "nahi", "होय", "नाही"  confirm or reject the suggested medicine
  a number            "20"                            the quantity, when it was missing
  a choice            "2" or a brand name             when several medicines were offered
  anything else       "Pantop 40"                     a corrected name, matched again from scratch
  skip                "chhodo", "skip"                leave that line out

A "yes" is remembered for that chemist, so the same short form is not asked again.
Every message the agent sends still goes through the guard in agent.process.
"""
import re
from difflib import SequenceMatcher

from . import data as D
from .agent import process
from .match import norm
from .parse import normalise_text

YES = {"haan", "han", "ha", "haa", "ji", "yes", "y", "yep", "ok", "okay", "theek", "thik", "sahi", "correct",
       "right", "hoy", "ho", "होय", "हो", "हां", "हाँ", "हा", "जी", "बरोबर", "सही", "ठीक", "हो"}
NO = {"nahi", "nahin", "nhi", "na", "no", "nope", "nako", "नाही", "नहीं", "नही", "नको", "ना"}
SKIP = {"skip", "cancel", "chhodo", "chodo", "hatao", "rehne", "छोड़ो", "छोडो", "हटाओ", "वगळा", "राहू"}

REASK = {
    "Hinglish": "Kripya upar diye options mein se ek ka naam ya number bata dijiye.",
    "Marathi": "कृपया वरीलपैकी एकाचे नाव किंवा क्रमांक सांगा.",
}
REASK_YN = {
    "Hinglish": "Kripya sirf haan ya nahi bata dijiye.",
    "Marathi": "कृपया फक्त होय किंवा नाही सांगा.",
}
REASK_QTY = {
    "Hinglish": "Kripya sirf quantity (number) bhej dijiye, jaise 20.",
    "Marathi": "कृपया फक्त प्रमाण (संख्या) सांगा, उदा. 20.",
}


def _tokens(text):
    return [t for t in re.split(r"[\s,.;!?]+", text.strip().lower()) if t]


def classify(text):
    """Return (intent, rest_text). intent in yes, no, skip, other."""
    toks = _tokens(text)
    if not toks:
        return "other", ""
    if toks[0] in SKIP or (len(toks) > 1 and toks[1] in SKIP):
        return "skip", ""
    no_hit = [t for t in toks if t in NO]
    if no_hit:
        rest = " ".join(t for t in toks if t not in NO)
        return "no", rest
    if toks[0] in YES:
        return "yes", " ".join(toks[1:])
    return "other", text.strip()


class Conversation:
    def __init__(self, order, sie, audio_path=None, image_path=None, log=True, pre_read=None):
        """pre_read=(text, source) when the message was already transcribed (a voice command)."""
        self.order, self.sie = order, sie
        self.log, self.conv_id = log, None
        self.audio_path, self.image_path = audio_path, image_path
        self.state = dict(resolve={}, exclude={}, rename={}, qty={}, drop=set())
        if pre_read:
            self.state["pre_read"] = pre_read
        self.turns = []  # (who, text, meta)
        self.result = None
        self._run(first=True)

    # ------------------------------------------------------------------ helpers
    def _run(self, first=False):
        self.result = process(self.order, self.sie, self.audio_path, self.image_path, self.state)
        if first:
            self.state["pre_read"] = (self.result["input_text"], self.result["input_source"])
            self.turns.append(("buyer", self.result["input_text"],
                               dict(channel=self.result["channel"], source=self.result["input_source"])))
        self._say(self.result["reply"], guard=self.result["guard"])
        self._save()

    def _save(self):
        """Keep the history database in step with the conversation (one row per conversation)."""
        if self.log:
            self.conv_id = D.save_conversation(self.conv_id, self.result, self.turns, self.open)

    def _say(self, text, guard=None):
        self.turns.append(("agent", text, dict(guard=guard, decision=self.result["decision"])))
        if self.log and self.conv_id is not None:  # a re-ask that does not re-run the order
            self._save()

    @property
    def language(self):
        return self.result["language"]

    def target(self):
        """The line the agent is waiting on, or None when nothing is open."""
        if self.result["decision"] == "hold":
            return None
        ro = self.result.get("reorder")
        if ro and ro["answer"] is None:  # "same as last time" is confirmed before anything else
            return dict(key="__reorder__", reorder=True, qty_missing=False, substitute=None,
                        match=dict(status="reorder", plausible=[], alternatives=[]))
        for l in self.result["lines"]:
            sb = l.get("substitute")
            if l["qty_missing"] or l["match"]["status"] in ("ask", "no_match") or (sb and sb["answer"] is None):
                return l
        return None

    @property
    def open(self):
        return self.target() is not None

    # -------------------------------------------------------------------- reply
    def buyer_says(self, text):
        t = self.target()
        if t is None:
            return
        self.turns.append(("buyer", text, dict(channel="text", source="text")))
        intent, rest = classify(text)
        key, lang = t["key"], self.language

        if intent == "skip":
            self.state["drop"].add(key)
            return self._run()

        yn = {"yes": "yes", "no": "no"}.get(intent)
        if t.get("reorder"):
            if not yn:
                return self._say(REASK_YN[lang if lang in REASK_YN else "Hinglish"])
            self.state["reorder"] = yn
            return self._run()
        if t.get("substitute") and t["substitute"]["answer"] is None:
            if not yn:
                return self._say(REASK_YN[lang if lang in REASK_YN else "Hinglish"])
            self.state.setdefault("sub", {})[key] = yn
            return self._run()

        if t["qty_missing"]:
            nums = re.findall(r"\d+", normalise_text(text))
            if not nums:
                return self._say(REASK_QTY[lang if lang in REASK_QTY else "Hinglish"])
            self.state["qty"][key] = int(nums[0])
            return self._run()

        status = t["match"]["status"]
        opts = t["match"].get("plausible") or t["match"]["alternatives"][:1]

        if status == "ask":
            pick = None
            body = normalise_text(text).strip()
            if len(opts) > 1 and body.isdigit() and 1 <= int(body) <= len(opts):
                pick = opts[int(body) - 1]
            elif len(opts) > 1:
                best = max(opts, key=lambda a: SequenceMatcher(None, norm(rest or text), norm(a["brand"])).ratio())
                if intent in ("other", "yes") and rest and \
                        SequenceMatcher(None, norm(rest), norm(best["brand"])).ratio() >= 0.6:
                    pick = best
            elif intent == "yes":
                pick = opts[0]
            if pick:
                D.learn_alias(self.order["customer_id"], key, pick["sku"], by="buyer")
                self.state["resolve"][key] = pick["sku"]
                return self._run()
            if intent == "no":
                for a in opts:  # "not that one"
                    self.state["exclude"].setdefault(key, set()).add(a["sku"])
                if rest:
                    self.state["rename"][key] = rest
                return self._run()
            if intent == "yes":  # "yes" to a multiple-choice question
                return self._say(REASK[lang if lang in REASK else "Hinglish"])
            self.state["rename"][key] = text.strip()  # a corrected name
            self.state["exclude"].pop(key, None)
            return self._run()

        # no_match: the agent could not find it, so any new text is a corrected name
        if intent in ("other", "yes", "no") and (rest or intent == "other"):
            self.state["rename"][key] = (rest or text).strip()
            self.state["exclude"].pop(key, None)
            return self._run()
        self.state["drop"].add(key)
        return self._run()
