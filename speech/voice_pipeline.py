# ==========================================
# MISTYCARE - VOICE INTERACTION PIPELINE
# Roadmap 7.3 (with 7.4 VAD gating, 7.5 state management, 7.6 timing)
# ==========================================

"""Audio in -> speech detection -> transcription -> AI -> speech out.

The pipeline is transport-independent: the API (or a future microphone
loop) passes WAV bytes in and gets a structured result back. Audio and
transcripts are never stored or logged here; the transcript continues
through the normal conversation path, which follows its own persistence
rules.
"""

import threading
import time
from collections import deque

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class VoiceInteractionPipeline:
    """Coordinate one voice turn across the speech and companion services."""

    REPEAT_PROMPT = "Sorry, I didn't catch that clearly. Could you say it again?"

    OUTCOME_RESPONDED = "RESPONDED"
    OUTCOME_NO_SPEECH = "NO_SPEECH"
    OUTCOME_LOW_CONFIDENCE = "LOW_CONFIDENCE"
    OUTCOME_AI_FAILED = "AI_FAILED"
    OUTCOME_INTERRUPTED = "INTERRUPTED"

    def __init__(self, speech_to_text, companion, interaction_manager,
                 speech_output=None, voice_activity=None, metrics_capacity=100):
        self.logger = setup_logger("MistyCare.VoicePipeline")
        self.speech_to_text = speech_to_text
        self.companion = companion
        self.interaction_manager = interaction_manager
        self.speech_output = speech_output
        self.voice_activity = voice_activity
        self._metrics = deque(maxlen=metrics_capacity)
        self._lock = threading.Lock()

    # ==========================================
    # PUBLIC API
    # ==========================================

    def process(self, audio, conversation_id=None, speak_response=False):
        if not isinstance(speak_response, bool):
            return {"success": False, "error": "speak_response must be a boolean."}
        if self.speech_to_text is None or self.companion is None or self.interaction_manager is None:
            return {"success": False, "error": "Voice pipeline dependencies are unavailable."}

        began = self.interaction_manager.begin()
        if not began.get("success"):
            return {"success": False, "error": began.get("error", "Speech interaction could not start.")}
        interaction_id = began["interaction_id"]
        stage_times = {}
        result = None
        try:
            result = self._run(audio, conversation_id, speak_response, interaction_id, stage_times)
            return result
        except Exception as exc:
            handle_error("VoicePipeline", exc)
            result = {"success": False, "error": "Voice interaction failed."}
            return result
        finally:
            finished = self.interaction_manager.finish(interaction_id)
            if isinstance(result, dict):
                if finished.get("timing") is not None:
                    result["timing"] = finished["timing"]
                result.setdefault("processing_seconds", {}).update(stage_times)
                self._record(result)

    def get_metrics_summary(self):
        with self._lock:
            records = list(self._metrics)
        outcomes = {}
        for record in records:
            outcomes[record["outcome"]] = outcomes.get(record["outcome"], 0) + 1

        def average(key):
            values = [r[key] for r in records if isinstance(r.get(key), (int, float))]
            return round(sum(values) / len(values), 3) if values else None

        return {
            "interactions": len(records),
            "outcomes": outcomes,
            "average_total_seconds": average("total_seconds"),
            "average_transcription_seconds": average("transcription_seconds"),
            "average_ai_seconds": average("ai_seconds"),
        }

    def get_status(self):
        return {
            "module": "VoiceInteractionPipeline",
            "speech_to_text_available": bool(getattr(self.speech_to_text, "initialized", False)),
            "speech_output_available": bool(getattr(self.speech_output, "initialized", False)),
            "voice_activity_gating": self.voice_activity is not None,
            "metrics": self.get_metrics_summary(),
        }

    # ==========================================
    # INTERNALS
    # ==========================================

    def _run(self, audio, conversation_id, speak_response, interaction_id, stage_times):
        manager = self.interaction_manager

        # 7.4: skip recognition entirely when no speech-like audio is present.
        if self.voice_activity is not None:
            started = time.perf_counter()
            activity = self.voice_activity.analyze_wav(audio)
            stage_times["voice_activity_seconds"] = round(time.perf_counter() - started, 3)
            if activity.get("success") is True and not activity.get("segments"):
                return self._outcome(self.OUTCOME_NO_SPEECH, recognition_status="NO_SPEECH_DETECTED",
                                     transcript="")

        started = time.perf_counter()
        transcription = self.speech_to_text.transcribe_wav(audio)
        stage_times["transcription_seconds"] = round(time.perf_counter() - started, 3)
        if transcription.get("success") is not True:
            return {"success": False, "error": transcription.get("error", "Speech recognition failed.")}

        if not manager.transition(interaction_id, "THINKING").get("success"):
            return self._outcome(self.OUTCOME_INTERRUPTED)

        status = transcription.get("recognition_status")
        transcript = transcription.get("transcript", "")
        base = {
            "recognition_status": status,
            "transcript": transcript,
            "confidence": transcription.get("confidence"),
        }

        if not transcript.strip():
            return self._outcome(self.OUTCOME_NO_SPEECH, **base)

        if status == "LOW_CONFIDENCE":
            speech = self._speak(interaction_id, self.REPEAT_PROMPT, speak_response)
            if speech == "INTERRUPTED":
                return self._outcome(self.OUTCOME_INTERRUPTED, **base)
            return self._outcome(self.OUTCOME_LOW_CONFIDENCE, reply_text=self.REPEAT_PROMPT,
                                 speech=speech, **base)

        started = time.perf_counter()
        conversation = self.companion.chat(transcript, conversation_id=conversation_id, speak_response=False)
        stage_times["ai_seconds"] = round(time.perf_counter() - started, 3)
        if manager.is_cancelled(interaction_id):
            return self._outcome(self.OUTCOME_INTERRUPTED, **base)

        if not isinstance(conversation, dict) or conversation.get("success") is not True:
            conversation = conversation if isinstance(conversation, dict) else {}
            fallback = conversation.get("fallback_response")
            speech = self._speak(interaction_id, fallback, speak_response) if fallback else None
            if speech == "INTERRUPTED":
                return self._outcome(self.OUTCOME_INTERRUPTED, **base)
            return self._outcome(
                self.OUTCOME_AI_FAILED,
                reply_text=fallback,
                speech=speech,
                conversation={
                    "success": False,
                    "conversation_id": conversation.get("conversation_id"),
                    "error": conversation.get("error", "Conversation failed."),
                    "reason": conversation.get("reason"),
                    "retryable": conversation.get("retryable"),
                },
                **base,
            )

        speech = self._speak(
            interaction_id, conversation.get("speech_text") or conversation.get("response"), speak_response
        )
        if speech == "INTERRUPTED":
            return self._outcome(self.OUTCOME_INTERRUPTED, **base)
        conversation["speech"] = speech
        return self._outcome(self.OUTCOME_RESPONDED, conversation=conversation, **base)

    def _speak(self, interaction_id, text, speak_response):
        """Speak ``text`` if requested. Returns a speech result, None, or "INTERRUPTED"."""
        if not speak_response or not text:
            return None
        manager = self.interaction_manager
        if not manager.transition(interaction_id, "SPEAKING").get("success") or manager.is_cancelled(interaction_id):
            return "INTERRUPTED"
        if self.speech_output is None:
            return {"success": False, "error": "Speech output service is unavailable."}
        return self.speech_output.speak(text)

    def _outcome(self, outcome, **fields):
        result = {
            "success": True,
            "outcome": outcome,
            "interrupted": outcome == self.OUTCOME_INTERRUPTED,
            "conversation": None,
        }
        result.update(fields)
        return result

    def _record(self, result):
        timing = result.get("timing") or {}
        processing = result.get("processing_seconds") or {}
        record = {
            "outcome": result.get("outcome") or ("ERROR" if result.get("success") is not True else "UNKNOWN"),
            "total_seconds": timing.get("total_seconds"),
            "transcription_seconds": processing.get("transcription_seconds"),
            "ai_seconds": processing.get("ai_seconds"),
        }
        with self._lock:
            self._metrics.append(record)
