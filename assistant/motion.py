# ==========================================
# AISTYCARE - AUTONOMOUS MOVEMENT (DeepSeek-chosen, safety-gated)
# Owner request 2026-12-07
# ==========================================

"""Let Aisty move on its own, choosing from a fixed menu of safe moves.

Patrol mode (owner request 2026-12-08) is the one switch for everything Aisty
does *by itself* with its wheels: DeepSeek-chosen moves, roaming the room,
turning its body to a caller. Moves the user asks for (voice, dashboard) still
run when patrol mode is off, with the same sensor checks.

DeepSeek never sends raw motor commands. It may end a reply with one tag such
as ``[action: nod]``; AIstyCARE looks the name up in ``ACTIONS`` and runs that
pre-defined, bounded move only if every safety check passes:

- Wheel moves are slow (the robot adapter caps speed at 20 % and every drive
  command stops on the robot after 1.5 s), short (each step <= 1.2 s) and few.
  ``speed`` (0.2-1.0, the dashboard slider) scales every move within that cap;
  moves can combine forward and turning speeds, so Aisty drives in curves.
- Before driving forward or backward AIstyCARE reads Aisty's time-of-flight
  distance sensor in that direction; no reading, or anything closer than
  ``MIN_CLEARANCE_M``, means no drive. Turning in place needs a front reading too.
- Aisty's own hazard system (bump and drop-off sensors) still stops it.
- No wheel moves while charging or during a safety alert. Self-chosen wheel
  moves also need patrol mode on and at most one every ``WHEEL_COOLDOWN_S``.
- Head and arm gestures never move the wheels and are always allowed.
- Every move ends in a stop.
"""

import threading
import time

from monitoring.logger import setup_logger

logger = setup_logger("AIstyCARE.Motion")

MIN_CLEARANCE_M = 0.5
WHEEL_COOLDOWN_S = 10
DEFAULT_SPEED = 0.6
SPEED_RANGE = (0.2, 1.0)

# name: (description for the AI, needs wheels, direction for clearance or None, steps)
# step: ("drive", linear, angular, seconds) | ("head", pitch, roll, yaw) | ("arms", left, right) | ("wait", seconds)
# Drive values are directions (-1..1, both non-zero = a curve) and are multiplied by the speed setting.
ACTIONS = {
    "nod": ("nod yes", False, None, [("head", 10, 0, 0), ("wait", 0.4), ("head", -10, 0, 0), ("wait", 0.4), ("head", 0, 0, 0)]),
    "shake_head": ("shake head no", False, None, [("head", 0, 0, 25), ("wait", 0.4), ("head", 0, 0, -25), ("wait", 0.4), ("head", 0, 0, 0)]),
    "tilt_head": ("tilt head curiously", False, None, [("head", -5, 20, 0), ("wait", 1.2), ("head", 0, 0, 0)]),
    "look_around": ("look left and right", False, None, [("head", 0, 0, 45), ("wait", 0.8), ("head", 0, 0, -45), ("wait", 0.8), ("head", 0, 0, 0)]),
    "wave": ("wave hello or goodbye", False, None, [("arms", 90, -25), ("wait", 0.5), ("arms", 90, 20), ("wait", 0.5), ("arms", 90, -25), ("wait", 0.5), ("arms", 90, 90)]),
    "shrug": ("shrug", False, None, [("arms", 40, 40), ("head", 0, 15, 0), ("wait", 0.8), ("arms", 90, 90), ("head", 0, 0, 0)]),
    "turn_left": ("turn a little to the left", True, "front", [("drive", 0, 1, 0.8)]),
    "turn_right": ("turn a little to the right", True, "front", [("drive", 0, -1, 0.8)]),
    "come_closer": ("roll a little closer", True, "front", [("drive", 1, 0, 1.0)]),
    "back_up": ("roll back a little", True, "back", [("drive", -1, 0, 1.0)]),
    "curve_left": ("roll forward in a gentle curve to the left", True, "front", [("drive", 1, 0.6, 1.2)]),
    "curve_right": ("roll forward in a gentle curve to the right", True, "front", [("drive", 1, -0.6, 1.2)]),
    "wiggle": ("happy little wiggle in place", True, "front", [("drive", 0, 1, 0.4), ("drive", 0, -1, 0.4), ("drive", 0, 1, 0.4)]),
    "dance": ("short dance in place", True, "front", [("arms", -20, 60), ("drive", 0, 1, 0.6), ("arms", 60, -20),
                                                   ("drive", 0, -1, 0.6), ("arms", -20, -20), ("wait", 0.4), ("arms", 90, 90)]),
}
# Misty's own built-in actions the AI may choose (names in robot/builtins.py). The scary or
# rude ones (terror, self-destruct, mad, angry...) are for people to press on the dashboard only.
ACTIONS.update({name: (description, False, None, [("builtin", builtin)]) for name, builtin, description in (
    ("love", "love", "show love with heart eyes"), ("hug", "hug", "open arms for a hug"),
    ("party", "party", "celebrate good news"), ("cute", "cute", "act cute or playful"),
    ("admire", "admire", "admire something"), ("surprise", "surprise", "be surprised"),
    ("concerned", "concerned", "show concern"), ("confused", "confused", "be puzzled"),
    ("suspicious", "suspicious", "be jokingly suspicious"), ("dizzy", "dizzy", "be dizzy"),
    ("cry", "cry-slow", "cry in sympathy or as a joke"), ("jump", "jump", "jump with fright"),
    ("slow_nod", "head-nod-slow", "agree warmly"))})


class MotionController:

    def __init__(self, robot, enabled=True, charging_provider=None, alert_provider=None,
                 sleep=None, monotonic=None, notifications=None, speed=DEFAULT_SPEED):
        self.robot = robot
        self.enabled = bool(enabled)  # patrol mode: Aisty may move by itself
        self.speed = self._clamp_speed(speed)
        self.charging_provider = charging_provider
        self.alert_provider = alert_provider
        self.notifications = notifications
        self._sleep = sleep or time.sleep
        self._mono = monotonic or time.monotonic
        self._lock = threading.Lock()
        self._last_wheels = -1e9
        self.history = []
        self.player = None  # starts a built-in action (ReactionEngine.play_action keeps the light right)

    # ------------------------------------------------------------------
    def prompt_guidance(self, extra=None):
        """Menu shown to DeepSeek (only moves that could currently run); extra = [(name, description)]."""
        names = [n for n, (_, wheels, _, _) in ACTIONS.items() if self.enabled or not wheels]
        menu = "; ".join([f"{n} ({ACTIONS[n][0]})" for n in names] + [f"{n} ({d})" for n, d in (extra or [])])
        return ("You are inside a small robot that can move. If a movement would make your reply feel more "
                "natural, add exactly one tag at the very end of the reply, like [action: nod]. Choose only from: "
                f"{menu}. Use at most one tag, only when it fits, and never mention the tag in words.")

    def allowed_actions(self):
        return [n for n, (_, wheels, _, _) in ACTIONS.items() if self.enabled or not wheels]

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.robot.stop()
        return {"success": True, "enabled": self.enabled}

    @staticmethod
    def _clamp_speed(speed):
        try:
            speed = float(speed)
        except (TypeError, ValueError):
            speed = DEFAULT_SPEED
        return round(max(SPEED_RANGE[0], min(SPEED_RANGE[1], speed)), 2)

    def set_speed(self, speed):
        """0.2 (turtle) .. 1.0 (rabbit), always within the robot's speed cap."""
        self.speed = self._clamp_speed(speed)
        return {"success": True, "speed": self.speed}

    def scaled(self, linear, angular):
        """Direction (-1..1 each) times the speed setting."""
        clip = lambda v: max(-1.0, min(1.0, float(v)))
        return round(clip(linear) * self.speed, 3), round(clip(angular) * self.speed, 3)

    # ------------------------------------------------------------------
    def check(self, name, requested=False):
        """Return None if the move may run now, otherwise the reason it may not.

        requested=True: the user asked for it (voice or dashboard), so patrol
        mode and the cool-down don't apply; every sensor check still does."""
        action = ACTIONS.get(name)
        if action is None:
            return "unknown action"
        _, wheels, direction, _ = action
        if not wheels:
            return None
        if not self.enabled and not requested:
            return "autonomous movement is switched off"
        if self._safe(self.charging_provider):
            return "Aisty is on its charger"
        if self._safe(self.alert_provider):
            return "a safety alert is active"
        if not requested and self._mono() - self._last_wheels < WHEEL_COOLDOWN_S:
            return "moved too recently"
        reader = getattr(self.robot, "get_clearance", None)
        clearance = reader(direction) if callable(reader) else None
        if clearance is None:
            return f"no {direction} distance reading"
        if clearance < MIN_CLEARANCE_M:
            return f"obstacle {clearance:.2f} m {direction}"
        return None

    @staticmethod
    def explain(reason):
        """A short spoken explanation for a refused move."""
        if reason.startswith("obstacle"):
            distance = float(reason.split()[1])
            where = "behind" if reason.endswith("back") else "in front of"
            if distance <= 0:
                return "I can't move that way. There's a drop-off, so I'll stay here."
            return (f"I can't move that way safely. Something is about {round(distance * 100)} "
                    f"centimetres {where} me.")
        return {
            "Aisty is on its charger": "I'm on my charger, so I'll stay here.",
            "a safety alert is active": "I'll stay still during the safety alert.",
            "moved too recently": "Give me a few seconds before I move again.",
            "autonomous movement is switched off": "Patrol mode is off, so I won't move by myself.",
        }.get(reason, "I can't check that it's safe to move right now, so I'll stay here.")

    def perform(self, name, explain_refusal=False, requested=False):
        name = str(name or "").strip().lower()
        with self._lock:
            reason = self.check(name, requested=requested)
            if reason is not None:
                self._log(name, False, reason)
                if explain_refusal and ACTIONS.get(name, (None, False))[1] and self.notifications is not None:
                    self.notifications.notify(f"Move '{name}' skipped: {reason}.", level="INFO", category="MOTION",
                                              speak=self.explain(reason), moment="WORRIED")
                return {"success": False, "action": name, "reason": reason}
            _, wheels, _, steps = ACTIONS[name]
            if wheels:
                self._last_wheels = self._mono()
            ok = True
            try:
                for step in steps:
                    kind = step[0]
                    if kind == "drive":
                        ok = self.robot.move(*self.scaled(step[1], step[2])) is True and ok
                        self._sleep(step[3])
                        self.robot.stop()
                    elif kind == "head":
                        ok = self.robot.move_head(*step[1:]) is True and ok
                    elif kind == "arms":
                        ok = self.robot.move_arms(*step[1:]) is True and ok
                    elif kind == "builtin":
                        play = self.player or getattr(self.robot, "play_action", None)
                        ok = bool(play and play(step[1]) is True) and ok
                    elif kind == "wait":
                        self._sleep(step[1])
            finally:
                if wheels:
                    self.robot.stop()
            self._log(name, ok, None if ok else "robot rejected a step")
            return {"success": ok, "action": name}

    def _log(self, name, ok, reason):
        self.history = (self.history + [{"action": name, "done": ok, "reason": reason}])[-50:]
        if not ok:
            logger.info("Movement %s skipped: %s", name, reason)

    @staticmethod
    def _safe(provider):
        try:
            return bool(provider and provider())
        except Exception:
            return True  # unsure -> treat as unsafe

    def get_status(self):
        return {"module": "MotionController", "enabled": self.enabled, "patrol_mode": self.enabled,
                "speed": self.speed, "min_clearance_m": MIN_CLEARANCE_M,
                "wheel_cooldown_s": WHEEL_COOLDOWN_S, "actions": sorted(n for n, a in ACTIONS.items() if a[3][0][0] != "builtin"), "recent": self.history[-10:]}
