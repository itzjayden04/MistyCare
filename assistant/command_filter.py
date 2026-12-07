"""Decide whether something heard while Misty is awake is really a command for Misty.

Guards against false commands (owner request 2026-12-07):
- silence and background noise: no words, low recognition confidence;
- stray words: very short phrases that are not known commands;
- Misty's own voice: text that mostly repeats what Misty just said;
- people talking to each other: phrases that are not addressed to Misty.
  A phrase counts as addressed to Misty when it says "Misty", when it is a
  recognised command (stop, remind me, tell me a joke, ...), or when it comes
  within a few seconds after Misty asked a question.
"""

import re

from assistant import intents

MIN_CONFIDENCE = 0.55
ECHO_WINDOW_S = 30
ANSWER_WINDOW_S = 20
SHORT_COMMANDS = {"stop", "cancel", "sleep", "help", "yes", "no", "thanks", "pause", "quiet"}
SLEEP_PHRASES = re.compile(r"\b(go to sleep|that's all|that is all|goodbye misty|bye misty|good night misty|stop listening)\b")
FILLER = {"the", "a", "uh", "um", "huh", "hmm", "oh", "ah", "and", "but", "so", "yeah", "okay", "ok", "mm"}


def _words(text):
    return re.sub(r"[^a-z' ]+", " ", str(text or "").lower()).split()


def classify(text, confidence=None, status=None, last_spoken=None, last_spoken_at=None,
             last_question_at=None, now=0.0):
    """Return (decision, reason). decision: COMMAND, SLEEP or IGNORE."""
    words = _words(text)
    if status == "NO_SPEECH_RECOGNIZED" or not words:
        return "IGNORE", "silence"
    if status == "LOW_CONFIDENCE" or (confidence is not None and confidence < MIN_CONFIDENCE):
        return "IGNORE", "unclear sound"
    meaningful = [w for w in words if w not in FILLER]
    if not meaningful:
        return "IGNORE", "filler noise"
    if len(meaningful) < 2 and meaningful[0] not in SHORT_COMMANDS and "misty" not in meaningful:
        return "IGNORE", "too short"

    if last_spoken and last_spoken_at is not None and now - last_spoken_at <= ECHO_WINDOW_S:
        spoken = set(_words(last_spoken))
        if spoken and sum(w in spoken for w in meaningful) / len(meaningful) >= 0.6:
            return "IGNORE", "Misty's own voice"

    text_lower = " ".join(words)
    if SLEEP_PHRASES.search(text_lower):
        return "SLEEP", "asked to rest"
    if "misty" in words or "misty's" in words:
        return "COMMAND", "addressed to Misty"
    intent = intents.parse(text_lower)
    if intent.get("action") == "CONTROL" or intent.get("kind") not in (None, "CONVERSATION"):
        return "COMMAND", "recognised command"
    if last_question_at is not None and now - last_question_at <= ANSWER_WINDOW_S:
        return "COMMAND", "answer to Misty's question"
    return "IGNORE", "not addressed to Misty"
