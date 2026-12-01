# ==========================================
# MISTYCARE - AMBIENT PRESENCE
# Roadmap 4.6
# ==========================================

"""Passive companion mode: gentle, silent signs of life between interactions.

Design rules (non-intrusive behaviour):
- Never speaks and never starts a conversation (that is 4.8 proactive engagement).
- Only allowlisted expressions and soft LED colours; optional tiny turns,
  simulation-only and off by default.
- Pauses while any interaction is busy (speech, movement routines).
- Quiet mode: during quiet hours the robot rests (SLEEPY, LED off) and
  makes no further ambient changes until quiet hours end.
- Rate limited by a configurable interval (60 s to 30 min).
"""

import random
import threading
import time

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class AmbientPresenceService:

    BEHAVIOURS = (
        # (name, expression, LED colour)
        ("SOFT_GLOW", "NEUTRAL", (20, 60, 90)),
        ("CONTENT", "HAPPY", (30, 90, 60)),
        ("CURIOUS_LOOK", "CURIOUS", (60, 50, 110)),
        ("CALM", "NEUTRAL", (15, 40, 70)),
    )
    # Tiny "look around" turns (angular velocity, seconds). Simulation only.
    LOOK_TURN = (0.15, 0.4)

    MIN_INTERVAL = 60
    MAX_INTERVAL = 1800

    def __init__(self, robot, quiet_hours_provider=None, busy_provider=None,
                 mode="SIMULATION", clock=None, rng=None, sleep=None):
        self.logger = setup_logger("MistyCare.AmbientPresence")
        self.robot = robot
        self.quiet_hours_provider = quiet_hours_provider if callable(quiet_hours_provider) else (lambda: False)
        self.busy_provider = busy_provider if callable(busy_provider) else (lambda: False)
        self.mode = str(mode).strip().upper()
        self._clock = clock or time.monotonic
        self._rng = rng or random.Random()
        self._sleep = sleep or time.sleep
        self._lock = threading.Lock()
        self.enabled = False
        self.interval_seconds = 300
        self.allow_movement = False
        self._next_due = None
        self._resting = False
        self._last_behaviour = None
        self._counts = {"behaviours": 0, "skipped_busy": 0, "rests": 0, "failures": 0}
        self._stop_event = threading.Event()
        self._thread = None

    # ==========================================
    # CONFIGURATION
    # ==========================================

    def configure(self, enabled, interval_seconds=None, allow_movement=None):
        if not isinstance(enabled, bool):
            return {"success": False, "error": "enabled must be a boolean."}
        if interval_seconds is not None and (
            not isinstance(interval_seconds, int) or isinstance(interval_seconds, bool)
            or not self.MIN_INTERVAL <= interval_seconds <= self.MAX_INTERVAL
        ):
            return {"success": False, "error": "interval_seconds must be an integer from 60 to 1800."}
        if allow_movement is not None and not isinstance(allow_movement, bool):
            return {"success": False, "error": "allow_movement must be a boolean."}
        if enabled and self.mode != "SIMULATION":
            return {"success": False, "error": "Ambient presence is only available in simulation mode."}
        with self._lock:
            self.enabled = enabled
            if interval_seconds is not None:
                self.interval_seconds = interval_seconds
            if allow_movement is not None:
                self.allow_movement = allow_movement
            self._next_due = self._clock() + self.interval_seconds if enabled else None
        if not enabled:
            self._apply("NEUTRAL", (0, 0, 0))
            self._resting = False
        self.logger.info("Ambient presence %s.", "enabled" if enabled else "disabled")
        return {"success": True, **self._settings()}

    # ==========================================
    # BEHAVIOUR
    # ==========================================

    def tick(self):
        """Run at most one ambient step if one is due. Returns what happened."""
        with self._lock:
            if not self.enabled:
                return {"action": "DISABLED"}
            now = self._clock()

        try:
            quiet = self.quiet_hours_provider() is True
        except Exception:
            quiet = True  # fail quiet: never disturb when unsure
        if quiet:
            if not self._resting:
                self._apply("SLEEPY", (0, 0, 0))
                self._resting = True
                self._counts["rests"] += 1
                return {"action": "REST"}
            return {"action": "QUIET"}
        if self._resting:
            self._resting = False
            self._apply("NEUTRAL", (0, 0, 0))
            with self._lock:
                self._next_due = now + self.interval_seconds
            return {"action": "WAKE"}

        with self._lock:
            if self._next_due is not None and now < self._next_due:
                return {"action": "WAITING", "seconds_until_next": round(self._next_due - now, 1)}

        try:
            busy = self.busy_provider() is True
        except Exception:
            busy = True
        if busy:
            self._counts["skipped_busy"] += 1
            with self._lock:
                self._next_due = now + self.interval_seconds
            return {"action": "SKIPPED_BUSY"}

        choices = [b for b in self.BEHAVIOURS if b[0] != self._last_behaviour]
        name, expression, colour = self._rng.choice(choices)
        ok = self._apply(expression, colour)
        moved = False
        if ok and self.allow_movement and self.mode == "SIMULATION":
            moved = self._look_around()
        with self._lock:
            self._next_due = now + self.interval_seconds
            self._last_behaviour = name
        if not ok:
            self._counts["failures"] += 1
            return {"action": "FAILED"}
        self._counts["behaviours"] += 1
        return {"action": "BEHAVIOUR", "behaviour": name, "moved": moved}

    def _apply(self, expression, colour):
        if self.robot is None:
            return False
        try:
            expression_ok = self.robot.set_expression(expression) is True
            led_ok = self.robot.set_led(*colour) is True
            return expression_ok and led_ok
        except Exception:
            handle_error("AmbientPresence", RuntimeError("Ambient robot command failed."))
            return False

    def _look_around(self):
        angular, seconds = self.LOOK_TURN
        direction = self._rng.choice((-1, 1))
        try:
            if self.robot.move(0.0, angular * direction) is not True:
                return False
            self._sleep(seconds)
            return True
        except Exception:
            handle_error("AmbientPresence", RuntimeError("Ambient movement failed."))
            return False
        finally:
            try:
                self.robot.stop()
            except Exception:
                handle_error("AmbientPresence", RuntimeError("Ambient safe-stop failed."))

    # ==========================================
    # WORKER
    # ==========================================

    def start(self, poll_seconds=5.0):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"success": True, "message": "Ambient presence worker is already running."}
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, args=(poll_seconds,),
                                            name="MistyCareAmbientPresence", daemon=True)
            self._thread.start()
        return {"success": True, "message": "Ambient presence worker started."}

    def stop(self, timeout=5):
        with self._lock:
            thread = self._thread
        if thread is None or not thread.is_alive():
            return {"success": True, "message": "Ambient presence worker is already stopped."}
        self._stop_event.set()
        thread.join(timeout=timeout)
        return {"success": not thread.is_alive()}

    def _run(self, poll_seconds):
        while not self._stop_event.wait(poll_seconds):
            try:
                self.tick()
            except Exception:
                handle_error("AmbientPresence", RuntimeError("Ambient presence tick failed."))

    # ==========================================
    # STATUS
    # ==========================================

    def _settings(self):
        return {"enabled": self.enabled, "interval_seconds": self.interval_seconds,
                "allow_movement": self.allow_movement}

    def get_status(self):
        with self._lock:
            settings = self._settings()
            counts = dict(self._counts)
            running = self._thread is not None and self._thread.is_alive()
        return {
            "module": "AmbientPresenceService",
            "mode": self.mode,
            **settings,
            "resting": self._resting,
            "worker_running": running,
            "speaks": False,
            "statistics": counts,
        }
