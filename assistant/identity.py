"""Who the robot is: names, the wake phrase, and how the recogniser mishears them.

Owner request 2026-12-30: the product is AIstyCARE and the robot is Aisty.
"Aisty" is not in the offline English speech model's vocabulary, so the model
writes the nearest words it knows ("ice tea", "icy", "eyes the", "i see" ...).
The variants below were collected on 2026-12-30 by playing synthetic voices
saying "Hello Aisty" (EYE-stee and AY-stee) through the real recogniser; they
still need a check with real voices through the robot's microphone.

- STRONG variants are rarely said after a greeting, so they count anywhere
  after "hello", "hi" or "hey".
- WEAK variants are ordinary words ("hello, I see you're home"), so they count
  only when the phrase stops there.
"""

import re

PRODUCT_NAME = "AIstyCARE"
ROBOT_NAME = "Aisty"
WAKE_PHRASE = "Hello Aisty"

_GREETING = r"(?:hello|hallo|hullo|hi|hey|halo)"
_GAP = r"(?:\s+(?:way|a))?"  # "Hello A-I-stee" is heard as "hello way ice tea"
_EXACT = r"(?:aisty|aistee|aistie|eisty|isty|icie|ai\s+st(?:y|ee|ea)|a\s+i\s+st(?:y|ee))"
_STRONG = (r"(?:iced?\s+tea|icy|eyes\s+(?:tea|t|the|d|die)|ice\s+(?:t|the|d|doing|die|team)|nice\s+d"
           r"|i'd\s+die)")
_WEAK = (r"(?:i\s+(?:see|stay|study|tea|ski|style|doing|stuck|steal)|style|sti|a\s+(?:t|city)|a's\s+t"
         r"|(?:waste|east)\s+he)")

_WAKE = re.compile(rf"\b{_GREETING}{_GAP}\s+(?:{_EXACT}|{_STRONG})\b"
                   rf"|\b{_GREETING}{_GAP}\s+{_WEAK}(?:\s+please)?$")
_AFTER_WORD = re.compile(rf"\b({_GREETING}|okay|ok|bye|goodbye|good\s+night|good\s+morning|thanks|thank\s+you|stop|stay|wait)"
                         rf"{_GAP}\s+(?:{_EXACT}|{_STRONG})\b")
_AT_START = re.compile(rf"^(?:{_EXACT}|{_STRONG})\s+(?=\S)")
_ANYWHERE = re.compile(rf"\b{_EXACT}\b")
_WEAK_END = re.compile(rf"\b({_GREETING}){_GAP}\s+{_WEAK}((?:\s+please)?)$")


def _clean(text):
    return " ".join(re.sub(r"[^a-z' ]+", " ", str(text or "").lower()).split())


def is_wake_phrase(transcript):
    """True when the transcript contains "Hello Aisty" as the recogniser writes it."""
    return _WAKE.search(_clean(transcript)) is not None


def normalise(transcript):
    """Write the robot's misheard name as "aisty" so commands and the AI see the right word."""
    text = str(transcript or "")
    lowered = " ".join(text.lower().split())
    result = _AFTER_WORD.sub(r"\1 aisty", lowered)
    result = _AT_START.sub("aisty ", result)
    result = _WEAK_END.sub(r"\1 aisty\2", result)
    result = _ANYWHERE.sub("aisty", result)
    return text if result == lowered else result


def spoken(text):
    """How written names should be read aloud ("AIstyCARE" would be spelled letter by letter)."""
    return re.sub(r"\bAIstyCARE\b", "Aisty Care", str(text))
