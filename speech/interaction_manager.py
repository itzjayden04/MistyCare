"""Concurrency-safe state for caller-supplied voice interactions."""

import threading
import time
import uuid


class SpeechInteractionManager:
    """Track one bounded voice request and allow it to be cancelled safely.

    Interruption prevents further conversation or speech dispatch when observed.
    It cannot stop a provider call already in progress. When a
    ``playback_stopper`` callable is supplied (for example
    ``SpeechOutputService.stop``), interrupting also stops robot playback.
    """

    STATES = {"IDLE", "LISTENING", "THINKING", "SPEAKING", "INTERRUPTED"}

    def __init__(self, timeout_seconds=180, clock=None, playback_stopper=None):
        if (not isinstance(timeout_seconds, (int, float))
                or isinstance(timeout_seconds, bool) or timeout_seconds <= 0):
            raise ValueError("timeout_seconds must be a positive number.")
        self.timeout_seconds = float(timeout_seconds)
        self._clock = clock or time.monotonic
        self.playback_stopper = playback_stopper if callable(playback_stopper) else None
        self._lock = threading.Lock()
        self._interaction_id = None
        self._state = "IDLE"
        self._updated_at = None
        self._started_at = None
        self._stage_started_at = None
        self._stage_durations = {}

    def begin(self):
        with self._lock:
            self._expire_if_needed()
            if self._interaction_id is not None:
                return {"success": False, "error": "A speech interaction is already active."}
            self._interaction_id = uuid.uuid4().hex
            self._state = "LISTENING"
            self._updated_at = self._clock()
            self._started_at = self._updated_at
            self._stage_started_at = self._updated_at
            self._stage_durations = {}
            return {"success": True, "interaction_id": self._interaction_id, "state": self._state}

    def transition(self, interaction_id, next_state):
        if next_state not in {"THINKING", "SPEAKING"}:
            return {"success": False, "error": "Unsupported speech interaction state."}
        with self._lock:
            self._expire_if_needed()
            if interaction_id != self._interaction_id or self._state == "INTERRUPTED":
                return {"success": False, "error": "Speech interaction was interrupted or expired."}
            allowed = {"LISTENING": {"THINKING"}, "THINKING": {"SPEAKING"}}
            if next_state not in allowed.get(self._state, set()):
                return {"success": False, "error": "Invalid speech interaction state transition."}
            now = self._clock()
            self._record_stage_duration(now)
            self._state = next_state
            self._updated_at = now
            self._stage_started_at = now
            return {"success": True, "interaction_id": interaction_id, "state": self._state}

    def is_cancelled(self, interaction_id):
        with self._lock:
            self._expire_if_needed()
            return interaction_id != self._interaction_id or self._state == "INTERRUPTED"

    def interrupt(self):
        with self._lock:
            self._expire_if_needed()
            if self._interaction_id is None:
                return {"success": False, "error": "No speech interaction is active."}
            now = self._clock()
            self._record_stage_duration(now)
            was_speaking = self._state == "SPEAKING"
            self._state = "INTERRUPTED"
            self._updated_at = now
            self._stage_started_at = now
            interaction_id = self._interaction_id
        playback_stopped = False
        if was_speaking and self.playback_stopper is not None:
            try:
                stopped = self.playback_stopper()
                playback_stopped = isinstance(stopped, dict) and stopped.get("success") is True
            except Exception:
                playback_stopped = False
        return {"success": True, "interaction_id": interaction_id, "state": "INTERRUPTED",
                "playback_stopped": playback_stopped}

    def finish(self, interaction_id):
        with self._lock:
            self._expire_if_needed()
            if interaction_id != self._interaction_id:
                return {
                    "success": True,
                    "state": self._state,
                    "expired_or_replaced": True,
                    "timing": None,
                }
            now = self._clock()
            self._record_stage_duration(now)
            timing = {
                "total_seconds": round(max(0.0, now - self._started_at), 3),
                "stage_seconds": {
                    state.lower(): round(duration, 3)
                    for state, duration in self._stage_durations.items()
                },
            }
            self._interaction_id = None
            self._state = "IDLE"
            self._updated_at = None
            self._started_at = None
            self._stage_started_at = None
            self._stage_durations = {}
            return {"success": True, "state": self._state, "timing": timing}

    def get_status(self):
        with self._lock:
            self._expire_if_needed()
            elapsed = max(0.0, self._clock() - self._updated_at) if self._updated_at is not None else 0.0
            return {
                "module": "SpeechInteractionManager",
                "state": self._state,
                "active": self._interaction_id is not None,
                "interrupted": self._state == "INTERRUPTED",
                "timeout_seconds": self.timeout_seconds,
                "seconds_until_timeout": round(max(0.0, self.timeout_seconds - elapsed), 2)
                if self._interaction_id is not None else None,
                "microphone_capture_available": False,
                "playback_cancellation_available": self.playback_stopper is not None,
            }

    def _expire_if_needed(self):
        if self._updated_at is not None and self._clock() - self._updated_at >= self.timeout_seconds:
            self._interaction_id = None
            self._state = "IDLE"
            self._updated_at = None
            self._started_at = None
            self._stage_started_at = None
            self._stage_durations = {}
            return True
        return False

    def _record_stage_duration(self, now):
        if self._stage_started_at is None:
            return
        elapsed = max(0.0, now - self._stage_started_at)
        self._stage_durations[self._state] = self._stage_durations.get(self._state, 0.0) + elapsed
