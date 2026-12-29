# ==========================================
# AISTYCARE - AI RESPONSE PROCESSING
# Roadmap 2.7.4 [Section 9.2.4]
# ==========================================

"""Validate, clean and normalize responses returned by an AI provider.

Responsibilities:
- Validate the provider result structure.
- Clean response text (control / invisible characters, line endings,
  excessive whitespace, leading speaker labels).
- Detect responses that echo internal prompt or context markers.
- Interpret the provider finish reason (content filter, truncation).
- Enforce a maximum response length, truncating at a sentence boundary.
- Produce a plain ``speech_text`` variant suitable for robot speech.
- Forward only allowlisted, bounded metadata (model, finish reason,
  token usage). Provider bodies are never forwarded.
"""

import re
import threading
import unicodedata

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class AIResponseProcessor:
    """Convert provider result dictionaries into a stable application result."""

    MAX_MODEL_LENGTH = 128
    MAX_FINISH_REASON_LENGTH = 64
    USAGE_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")

    # Finish reasons that mean the provider withheld or refused content.
    BLOCKED_FINISH_REASONS = frozenset({"content_filter", "insufficient_system_resource"})
    # Finish reasons that mean the provider stopped because of a token limit.
    TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens"})

    # When the provider cut a reply short, drop the unfinished last sentence
    # only if the complete sentences keep at least this share of the text.
    PROVIDER_TRIM_RATIO = 0.25

    # Text that only appears in AIstyCARE's own request construction. If a
    # response contains it, the model is echoing its prompt or context.
    INTERNAL_MARKERS = (
        "[retrieved memory context]",
    )
    # Section headers of the AIstyCARE system prompt (ai/system_prompt.py).
    # Two or more in one response means the system prompt is being leaked.
    SYSTEM_PROMPT_HEADERS = (
        "personality:",
        "communication style:",
        "companionship guidelines:",
        "safety and trust guidelines:",
        "memory and privacy guidelines:",
        "response guidelines:",
    )

    # Leading speaker labels a model sometimes prepends ("Assistant: Hi").
    _SPEAKER_LABEL = re.compile(
        r"^\s*(?:assistant|aistycare|aisty|mistycare|misty|ai)\s*:\s*", re.IGNORECASE
    )
    # End of a sentence, optionally followed by closing quotes/brackets.
    _SENTENCE_END = re.compile(r"[.!?。！？](?:[\"')\]]+)?(?=\s|$)")

    def __init__(self, max_response_length=12000, min_truncation_ratio=0.5):
        self.logger = setup_logger("AIstyCARE.AIResponseProcessor")
        if (
            not isinstance(max_response_length, int)
            or isinstance(max_response_length, bool)
            or max_response_length <= 0
        ):
            raise ValueError("max_response_length must be a positive integer.")
        if (
            not isinstance(min_truncation_ratio, (int, float))
            or isinstance(min_truncation_ratio, bool)
            or not 0 < min_truncation_ratio <= 1
        ):
            raise ValueError("min_truncation_ratio must be in the range (0, 1].")
        self.max_response_length = max_response_length
        self.min_truncation_ratio = float(min_truncation_ratio)

        self._lock = threading.Lock()
        self._counters = {"processed": 0, "rejected": 0, "provider_failures": 0, "adjusted": 0}

    # ==========================================
    # PUBLIC API
    # ==========================================

    def process(self, provider_result):
        """Validate provider output and return a stable, safe result.

        Successful result keys: success, response, speech_text, model,
        finish_reason, usage, truncated, notes.
        Failed result keys: success (False), response (None), model, error,
        and ``reason`` (a short machine-readable code).
        """
        model = None
        try:
            if not isinstance(provider_result, dict):
                return self._reject(None, "invalid_structure",
                                    "AI provider result must be a dictionary.")

            model = self._safe_text(provider_result.get("model"), self.MAX_MODEL_LENGTH)

            if provider_result.get("success") is not True:
                self.logger.warning("AI provider returned an unsuccessful result.")
                self._count("provider_failures")
                return {
                    "success": False,
                    "response": None,
                    "model": model,
                    "error": "AI provider request failed.",
                    "reason": "provider_failure",
                }

            finish_reason = self._safe_text(
                provider_result.get("finish_reason"), self.MAX_FINISH_REASON_LENGTH
            )
            normalized_finish = finish_reason.lower() if finish_reason else None
            if normalized_finish in self.BLOCKED_FINISH_REASONS:
                return self._reject(model, "content_blocked",
                                    "AI provider withheld the response.")

            response = provider_result.get("response")
            if not isinstance(response, str):
                return self._reject(model, "invalid_response",
                                    "AI provider response must be a string.")

            notes = []
            response, action = self.extract_action(response)
            if action:
                notes.append("action_tag_removed")
            response = self.clean_text(response, notes)
            if not response:
                return self._reject(model, "empty_response",
                                    "AI provider response is empty.")

            if self._contains_internal_marker(response):
                return self._reject(model, "internal_context_echo",
                                    "AI response echoed internal context.")

            truncated = normalized_finish in self.TRUNCATED_FINISH_REASONS
            if truncated:
                notes.append("provider_truncated")
                trimmed = self._trim_to_sentence(response, len(response))
                if trimmed != response:
                    response = trimmed
                    notes.append("trimmed_incomplete_sentence")

            if len(response) > self.max_response_length:
                response = self._trim_to_sentence(response, self.max_response_length)
                truncated = True
                notes.append("length_limited")

            speech_text = self.to_speech_text(response)
            if not speech_text:
                speech_text = response

            result = {
                "success": True,
                "response": response,
                "speech_text": speech_text,
                "model": model,
                "finish_reason": finish_reason,
                "usage": self._safe_usage(provider_result.get("usage")),
                "truncated": truncated,
                "notes": notes,
                "action": action,
            }
            self._count("processed")
            if notes:
                self._count("adjusted")
            self.logger.info(
                "AI response processed. Characters: %s | Truncated: %s | Notes: %s",
                len(response), truncated, ",".join(notes) or "none"
            )
            return result

        except Exception as exc:
            handle_error("AIResponseProcessor", exc)
            return self._reject(model, "processing_error",
                                "AI provider response could not be processed.",
                                log=False)

    # ==========================================
    # TEXT CLEANING
    # ==========================================

    @classmethod
    def clean_text(cls, text, notes=None):
        """Return ``text`` with unsafe/invisible characters and noise removed.

        ``notes`` (a list) receives a short code for each change made.
        """
        if notes is None:
            notes = []
        original = text

        text = text.replace("\r\n", "\n").replace("\r", "\n")

        cleaned_chars = []
        removed = False
        for char in text:
            if char in ("\n", "\t"):
                cleaned_chars.append(char)
                continue
            # Cc control, Cf format (zero-width, bidi overrides, BOM),
            # Cs surrogates, Co private use, Cn unassigned: all invisible
            # or unsafe in spoken/displayed text.
            category = unicodedata.category(char)
            if category in ("Cc", "Cf", "Cs", "Co", "Cn"):
                removed = True
                continue
            cleaned_chars.append(char)
        text = "".join(cleaned_chars)
        if removed:
            notes.append("control_characters_removed")

        # Trailing spaces per line, and at most one blank line in a row.
        text = "\n".join(line.rstrip() for line in text.split("\n"))
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = text.strip()

        without_label = cls._SPEAKER_LABEL.sub("", text, count=1)
        if without_label != text:
            text = without_label.strip()
            notes.append("speaker_label_removed")

        if text != original.strip() and not notes:
            notes.append("whitespace_normalized")
        return text

    _ACTION_TAG = re.compile(r"\[\s*action\s*:\s*([A-Za-z_]{2,30})\s*\]", re.IGNORECASE)

    @classmethod
    def extract_action(cls, text):
        """Remove every [action: name] tag; return (text, first action name or None)."""
        if not isinstance(text, str):
            return text, None
        found = cls._ACTION_TAG.findall(text)
        return cls._ACTION_TAG.sub("", text), (found[0].lower() if found else None)

    @staticmethod
    def to_speech_text(text):
        """Convert response text (possibly Markdown) into plain spoken text."""
        if not isinstance(text, str):
            return ""
        # Code blocks are not meaningful when spoken.
        text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
        text = re.sub(r"`([^`]*)`", r"\1", text)
        # Images and links: keep the visible label only.
        text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        # Bare URLs are not read aloud; refer to them generically.
        text = re.sub(r"https?://[^\s)\]]+", "the link", text)
        # Headings, block quotes and list markers at line start.
        text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)
        text = re.sub(r"(?m)^\s*>\s?", "", text)
        text = re.sub(r"(?m)^\s*(?:[-*+•]|\d+[.)])\s+", "", text)
        # Emphasis markers.
        text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
        text = re.sub(r"(?<!\w)[*_](\S(?:.*?\S)?)[*_](?!\w)", r"\1", text)
        text = re.sub(r"~~(.+?)~~", r"\1", text)
        # Horizontal rules and stray markup characters.
        text = re.sub(r"(?m)^\s*(?:[-*_]\s*){3,}$", "", text)
        text = text.replace("*", "").replace("#", "")

        # Join lines into sentences; a line without end punctuation gets a
        # full stop so list items are not run together when spoken.
        sentences = []
        for line in text.split("\n"):
            line = re.sub(r"\s+", " ", line).strip()
            if not line:
                continue
            if line[-1] not in ".!?:;,。！？":
                line += "."
            sentences.append(line)
        return " ".join(sentences).strip()

    # ==========================================
    # HELPERS
    # ==========================================

    def _trim_to_sentence(self, text, limit):
        """Cut ``text`` to at most ``limit`` characters, preferring a sentence end.

        A sentence boundary is only used if it keeps at least
        ``min_truncation_ratio`` of the allowed length; otherwise the text is
        cut at the last word boundary and an ellipsis is added.
        """
        window = text[:limit]
        if len(text) <= limit:
            # Used for provider truncation: drop a trailing unfinished sentence.
            matches = list(self._SENTENCE_END.finditer(window))
            if matches:
                end = matches[-1].end()
                if end == len(window.rstrip()):
                    return window.rstrip()
                if end >= len(window) * self.PROVIDER_TRIM_RATIO:
                    return window[:end].rstrip()
            return window.rstrip()

        matches = list(self._SENTENCE_END.finditer(window))
        if matches:
            end = matches[-1].end()
            if end >= limit * self.min_truncation_ratio:
                return window[:end].rstrip()

        cut = window[: max(limit - 1, 1)]
        space = cut.rfind(" ")
        if space >= limit * self.min_truncation_ratio:
            cut = cut[:space]
        return cut.rstrip(" ,;:-") + "…"

    @classmethod
    def _contains_internal_marker(cls, text):
        lowered = text.lower()
        if any(marker in lowered for marker in cls.INTERNAL_MARKERS):
            return True
        header_hits = sum(1 for header in cls.SYSTEM_PROMPT_HEADERS if header in lowered)
        return header_hits >= 2

    def _reject(self, model, reason, error, log=True):
        if log:
            self.logger.warning("AI response rejected. Reason: %s", reason)
        self._count("rejected")
        return {
            "success": False,
            "response": None,
            "model": model,
            "error": error,
            "reason": reason,
        }

    def _count(self, key):
        with self._lock:
            self._counters[key] += 1

    @staticmethod
    def _safe_text(value, max_length):
        """Accept short, non-empty metadata strings; discard other values."""
        if not isinstance(value, str):
            return None
        value = value.strip()
        if not value or len(value) > max_length:
            return None
        return value

    @classmethod
    def _safe_usage(cls, usage):
        """Return known token counters only; never forward provider objects."""
        if not isinstance(usage, dict):
            return None
        sanitized = {}
        for field in cls.USAGE_FIELDS:
            value = usage.get(field)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                sanitized[field] = value
        return sanitized or None

    # ==========================================
    # STATUS
    # ==========================================

    def get_status(self):
        with self._lock:
            counters = dict(self._counters)
        return {
            "module": "AIResponseProcessor",
            "initialized": True,
            "max_response_length": self.max_response_length,
            "statistics": counters,
        }
