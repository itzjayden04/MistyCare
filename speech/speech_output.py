# ==========================================
# AISTYCARE - TEXT-TO-SPEECH OUTPUT
# Roadmap 7.2
# ==========================================

"""Speech output orchestration using the configured robot interface."""

import threading
import time

from assistant.identity import spoken
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class SpeechOutputService:
    """Send validated text to Aisty's native speech capability.

    In development this routes to ``MistySimulation.speak``. A hardware
    implementation can use the same RobotInterface contract when authorized.

    Responsibilities (7.2): speech generation from AI responses, voice
    configuration (rate / pitch / volume), playback control (stop) and an
    estimated playback state. The robot does not report when speech ends,
    so the playback end time is estimated from word count and speech rate.
    """

    MAX_TEXT_LENGTH = 4000
    WORDS_PER_MINUTE = 150  # Typical TTS speed at speech_rate 1.0.
    DEFAULT_VOICE = {"speech_rate": 1.0, "pitch": 1.0, "volume": 80}
    LIMITS = {"speech_rate": (0.5, 2.0), "pitch": (0.5, 2.0), "volume": (0, 100)}

    def __init__(self, robot=None, clock=None):
        self.logger = setup_logger("AIstyCARE.SpeechOutput")
        self.robot = robot
        self.initialized = callable(getattr(robot, "speak", None))
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self.voice = dict(self.DEFAULT_VOICE)
        self._playback_started = None
        self._playback_ends = None
        self._utterances = 0

    def initialize(self, robot=None):
        """Bind a robot backend. Connection lifecycle remains application-owned."""
        if robot is not None:
            self.robot = robot
        if self.robot is None or not callable(getattr(self.robot, "speak", None)):
            self.initialized = False
            return {"success": False, "error": "Robot speech backend is unavailable."}
        self.initialized = True
        self.logger.info("Speech output service initialized.")
        return {"success": True, "message": "Speech output service initialized."}

    # ==========================================
    # SPEECH
    # ==========================================

    def estimate_duration(self, text):
        """Estimated playback seconds for ``text`` at the current speech rate."""
        words = max(1, len(text.split()))
        seconds = words / self.WORDS_PER_MINUTE * 60 / self.voice["speech_rate"]
        return round(seconds + 0.3, 2)  # small start-up allowance

    def speak(self, text):
        """Request speech output without logging the text itself."""
        if not self.initialized or self.robot is None:
            return {"success": False, "error": "Speech output service is not initialized."}
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "error": "Speech text must be a non-empty string."}

        normalized_text = " ".join(spoken(text).split())
        if len(normalized_text) > self.MAX_TEXT_LENGTH:
            return {"success": False, "error": "Speech text exceeds the configured length limit."}

        try:
            accepted = self.robot.speak(normalized_text)
            if accepted is not True:
                self.logger.warning("Robot backend did not accept speech output.")
                return {"success": False, "error": "Robot backend rejected speech output."}
        except Exception:
            # Do not forward backend exception text; it may contain the utterance.
            handle_error(
                "SpeechOutput",
                RuntimeError("Robot speech backend raised an exception.")
            )
            return {"success": False, "error": "Speech output failed."}

        estimated = self.estimate_duration(normalized_text)
        with self._lock:
            now = self._clock()
            self._playback_started = now
            self._playback_ends = now + estimated
            self._utterances += 1
        self.logger.info("Speech output accepted. Characters: %s", len(normalized_text))
        return {
            "success": True,
            "characters": len(normalized_text),
            "estimated_duration_seconds": estimated,
        }

    def stop(self):
        """Stop current playback when the backend supports it."""
        if not self.initialized or self.robot is None:
            return {"success": False, "error": "Speech output service is not initialized."}
        stopper = getattr(self.robot, "stop_speaking", None)
        try:
            stopped = callable(stopper) and stopper() is True
        except Exception:
            handle_error("SpeechOutput", RuntimeError("Robot stop-speaking call failed."))
            stopped = False
        if not stopped:
            return {"success": False, "error": "Playback cancellation is unavailable on this robot backend."}
        with self._lock:
            self._playback_ends = None
            self._playback_started = None
        return {"success": True, "message": "Speech playback stopped."}

    def get_playback_state(self):
        """Return SPEAKING while estimated playback is in progress, otherwise IDLE."""
        with self._lock:
            ends = self._playback_ends
            now = self._clock()
        if ends is not None and now < ends:
            return {"state": "SPEAKING", "estimated_remaining_seconds": round(ends - now, 2)}
        return {"state": "IDLE", "estimated_remaining_seconds": 0.0}

    # ==========================================
    # VOICE CONFIGURATION
    # ==========================================

    def configure_voice(self, speech_rate=None, pitch=None, volume=None):
        """Validate and apply voice settings. Omitted values keep their current setting."""
        if not self.initialized or self.robot is None:
            return {"success": False, "error": "Speech output service is not initialized."}
        requested = dict(self.voice)
        for name, value in (("speech_rate", speech_rate), ("pitch", pitch), ("volume", volume)):
            if value is None:
                continue
            low, high = self.LIMITS[name]
            if name == "volume":
                if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                    return {"success": False, "error": "volume must be an integer from 0 to 100."}
            elif (not isinstance(value, (int, float)) or isinstance(value, bool)
                  or not low <= value <= high):
                return {"success": False, "error": f"{name} must be a number from {low} to {high}."}
            requested[name] = value if name == "volume" else round(float(value), 2)

        setter = getattr(self.robot, "set_voice", None)
        try:
            applied = callable(setter) and setter(**requested) is True
        except Exception:
            handle_error("SpeechOutput", RuntimeError("Robot voice configuration failed."))
            applied = False
        if not applied:
            return {"success": False, "error": "Voice configuration is unavailable on this robot backend."}
        self.voice = requested
        self.logger.info("Voice settings updated.")
        return {"success": True, "voice": dict(self.voice)}

    # ==========================================
    # STATUS / LIFECYCLE
    # ==========================================

    def get_status(self):
        return {
            "module": "SpeechOutputService",
            "initialized": self.initialized,
            "robot_backend_available": self.robot is not None,
            "voice": dict(self.voice),
            "playback": self.get_playback_state(),
            "playback_cancellation_available": callable(getattr(self.robot, "stop_speaking", None)),
            "utterances": self._utterances,
        }

    def shutdown(self):
        self.initialized = False
        self.logger.info("Speech output service shut down.")
        return {"success": True, "message": "Speech output service shut down."}
