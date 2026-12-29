"""Decide whether something heard while Aisty is awake is really a command for Aisty.

Guards against false commands (owner request 2026-12-07):
- silence and background noise: no words, low recognition confidence;
- stray words: very short phrases that are not known commands;
- Aisty's own voice: text that mostly repeats what Aisty just said;
- people talking to each other: phrases that are not addressed to Aisty.
  A phrase counts as addressed to Aisty when it says "Aisty", when it is a
  recognised command (stop, remind me, tell me a joke, ...), or when it comes
  within a few seconds after Aisty asked a question.
"""

import re

from assistant import identity, intents

MIN_CONFIDENCE = 0.55
ECHO_WINDOW_S = 30
ANSWER_WINDOW_S = 20
SHORT_COMMANDS = {"stop", "cancel", "sleep", "help", "yes", "no", "thanks", "pause", "quiet"}
SLEEP_PHRASES = re.compile(r"\b(go to sleep|that's all|that is all|goodbye aisty|bye aisty|good night aisty|stop listening)\b")
FILLER = {"the", "a", "uh", "um", "huh", "hmm", "oh", "ah", "and", "but", "so", "yeah", "okay", "ok", "mm"}


def _words(text):
    return re.sub(r"[^a-z' ]+", " ", str(text or "").lower()).split()


def classify(text, confidence=None, status=None, last_spoken=None, last_spoken_at=None,
             last_question_at=None, now=0.0, expecting=False):
    """Return (decision, reason). decision: COMMAND, SLEEP or IGNORE.

    ``expecting`` = the robot just asked a check-in or game question, so one-word answers
    ("good", "seven") and answers that repeat words from the question count too."""
    words = _words(identity.normalise(text))
    if status == "NO_SPEECH_RECOGNIZED" or not words:
        return "IGNORE", "silence"
    if status == "LOW_CONFIDENCE" or (confidence is not None and confidence < MIN_CONFIDENCE):
        return "IGNORE", "unclear sound"
    if expecting and len(words) <= 8 and last_question_at is not None \
            and now - last_question_at <= ANSWER_WINDOW_S * 2 and not SLEEP_PHRASES.search(" ".join(words)):
        return "COMMAND", "answer to my question"
    meaningful = [w for w in words if w not in FILLER]
    if not meaningful:
        return "IGNORE", "filler noise"
    if len(meaningful) < 2 and meaningful[0] not in SHORT_COMMANDS and "aisty" not in meaningful:
        return "IGNORE", "too short"

    if last_spoken and last_spoken_at is not None and now - last_spoken_at <= ECHO_WINDOW_S:
        spoken = set(_words(last_spoken))
        if spoken and sum(w in spoken for w in meaningful) / len(meaningful) >= 0.6:
            return "IGNORE", "Aisty's own voice"

    text_lower = " ".join(words)
    if SLEEP_PHRASES.search(text_lower):
        return "SLEEP", "asked to rest"
    if "aisty" in words or "aisty's" in words:
        return "COMMAND", "addressed to Aisty"
    intent = intents.parse(text_lower)
    if intent.get("action") == "CONTROL" or intent.get("kind") not in (None, "CONVERSATION"):
        return "COMMAND", "recognised command"
    if last_question_at is not None and now - last_question_at <= ANSWER_WINDOW_S:
        return "COMMAND", "answer to Aisty's question"
    return "IGNORE", "not addressed to Aisty"
