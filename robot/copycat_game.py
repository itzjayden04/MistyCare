"""Simulation-mode copycat gesture game with explicit mock observations."""

import random
from threading import Lock


class CopycatMovementGame:
    """Track a short gesture imitation game without claiming sensor detection."""

    GESTURES = {
        "WAVE_LEFT": "Wave your left hand.",
        "WAVE_RIGHT": "Wave your right hand.",
        "STEP_FORWARD": "Take one small step forward, if comfortable.",
        "STEP_BACK": "Take one small step back, if comfortable.",
        "FREEZE": "Hold still for a moment.",
    }
    DEFAULT_ROUNDS = 5

    def __init__(self, mode="SIMULATION", rng=None):
        self.mode = str(mode).upper()
        self._rng = rng or random.SystemRandom()
        self._lock = Lock()
        self._state = {
            "status": "IDLE",
            "round": 0,
            "rounds_total": self.DEFAULT_ROUNDS,
            "score": 0,
            "target_gesture": None,
        }

    def start(self):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Copycat game is restricted to simulation mode."}
        with self._lock:
            if self._state["status"] == "ACTIVE":
                return {"success": False, "error": "A copycat game is already active."}
            sequence = [self._rng.choice(tuple(self.GESTURES)) for _ in range(self.DEFAULT_ROUNDS)]
            self._state = {
                "status": "ACTIVE",
                "round": 1,
                "rounds_total": self.DEFAULT_ROUNDS,
                "score": 0,
                "target_gesture": sequence[0],
                "_sequence": sequence,
            }
            return {"success": True, **self._public_state()}

    def observe(self, gesture):
        if not isinstance(gesture, str) or gesture not in self.GESTURES:
            return {"success": False, "error": "Gesture must be one of the supported labels."}
        with self._lock:
            if self._state["status"] != "ACTIVE":
                return {"success": False, "error": "No copycat game is active."}
            matched = gesture == self._state["target_gesture"]
            if matched:
                self._state["score"] += 1
            completed_round = self._state["round"]
            if completed_round >= self._state["rounds_total"]:
                self._state["status"] = "COMPLETED"
                self._state["target_gesture"] = None
            else:
                self._state["round"] += 1
                self._state["target_gesture"] = self._state["_sequence"][completed_round]
            result = {
                "success": True,
                "matched": matched,
                "feedback": "MATCH" if matched else "TRY_NEXT",
                "instruction": self.GESTURES[gesture],
                **self._public_state(),
                "input_source": "SIMULATED_USER_SELECTION",
            }
            if self._state["status"] == "COMPLETED":
                self._state.pop("_sequence", None)
            return result

    def cancel(self):
        with self._lock:
            if self._state["status"] == "ACTIVE":
                self._state.update({"status": "CANCELLED", "target_gesture": None})
                self._state.pop("_sequence", None)
            return {"success": True, **self._public_state()}

    def get_status(self):
        with self._lock:
            state = self._public_state()
        state.update({
            "module": "CopycatMovementGame",
            "mode": self.mode,
            "input_source": "SIMULATED_USER_SELECTION",
            "sensor_detection_available": False,
        })
        return state

    def _public_state(self):
        return {
            key: value
            for key, value in self._state.items()
            if not key.startswith("_")
        }
