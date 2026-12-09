"""Human-like reactions while Misty works (owner requirement 6).

Each moment maps to a face, an LED state from ``led_scheme`` and a small
head/arm gesture. Gestures never drive the wheels.
"""

from assistant import led_scheme

# Kept for callers/tests that refer to colours directly.
IDLE_LED = led_scheme.SCHEME["IDLE"][0]
LISTENING_LED = led_scheme.SCHEME["LISTENING"][0]
WORKING_LED = led_scheme.SCHEME["WORKING"][0]
ALERT_LED = led_scheme.SCHEME["ALERT"][0]

# moment: (expression, LED state, head (pitch, roll, yaw) or None, arms (left, right) or None)
REACTIONS = {
    "IDLE": ("NEUTRAL", "IDLE", (0, 0, 0), (90, 90)),
    "WAKE": ("HAPPY", "LISTENING", (-10, 0, 0), (90, -20)),        # look up, wave right arm
    "WAKE_GREET": ("HAPPY", "THINKING", (-10, 0, 0), (90, -20)),   # answering "Hello Misty" (not yet listening)
    "LISTENING": ("CURIOUS", "LISTENING", None, None),  # keep still: motor noise spoils the recording
    "THINKING": ("CURIOUS", "THINKING", (-15, 0, 15), None),       # glance up and aside
    "WORKING": ("NEUTRAL", "WORKING", (0, 0, 0), (90, 90)),
    "SPEAKING": ("HAPPY", "WORKING", (-5, 0, 0), (70, 70)),
    "JOKE": ("LOVE", "WORKING", (0, -10, 0), (40, 40)),            # playful arms
    "STORY": ("HAPPY", "WORKING", (-5, 5, 0), (70, 70)),
    "REMINDER": ("CURIOUS", "REMINDER", (-10, 0, 0), (90, 60)),
    "DONE": ("HAPPY", "IDLE", (0, 0, 0), (90, 90)),
    "PAUSED": ("SURPRISED", "PAUSED", (0, 15, 0), None),
    "RESUMED": ("HAPPY", "WORKING", (0, 0, 0), None),
    "NOT_UNDERSTOOD": ("CURIOUS", "LISTENING", (0, -15, 0), None),
    "ALERT": ("WORRIED", "ALERT", (-10, 0, 0), (90, 90)),
    "PANIC": ("PANIC", "ALERT", (-20, 0, 0), (-29, -29)),          # both arms up, head up
    "WORRIED": ("WORRIED", "REMINDER", (5, 10, 0), (80, 80)),
    "SAD": ("SAD", "WORKING", (15, 0, 0), (90, 90)),
    "CELEBRATE": ("HAPPY", "WORKING", (-15, 0, 0), (-20, -20)),    # arms up in joy
    "GREET_FRIEND": ("LOVE", "WORKING", (-10, 0, 0), (90, -20)),
    "LOW_BATTERY": ("SLEEPY", "LOW_BATTERY", (10, 0, 0), (90, 90)),  # droopy head
    "ERROR": ("WORRIED", "ERROR", (5, 0, 0), None),
}


class ReactionEngine:

    def __init__(self, robot, charging_provider=None, led_override=None):
        self.robot = robot
        self.charging_provider = charging_provider  # kept for compatibility; no longer hides the LED
        self.led_override = led_override  # maps an LED state to another (e.g. stay blue while awake)
        self.last = None
        self.led_state = None
        self.yaw_provider = None  # keeps the head turned towards the person during gestures
        # Body parts another task is using right now ("HEAD", "ARMS"): gestures leave them alone
        # so Misty can e.g. tell a joke while it follows someone (2026-12-09).
        self.held_parts_provider = None

    def _charging(self):
        try:
            return bool(self.charging_provider and self.charging_provider())
        except Exception:
            return False

    def react(self, moment, skip=None):
        """Face, light and gesture for a moment; ``skip`` = body parts not to move."""
        if skip is None and self.held_parts_provider is not None:
            try:
                skip = set(self.held_parts_provider() or ())
            except Exception:
                skip = set()
        skip = set(skip or ())
        reaction = REACTIONS.get(moment)
        if reaction is None or self.robot is None:
            return False
        expression, led_state, head, arms = reaction
        ok = True
        calls = [lambda: self.robot.set_expression(expression)]
        if self.led_override is not None:
            led_state = self.led_override(led_state) or led_state
        self.led_state = led_state
        calls.append(lambda: led_scheme.apply(self.robot, led_state))
        if head and "HEAD" not in skip:
            yaw = head[2]
            if self.yaw_provider is not None and yaw == 0:
                try:
                    yaw = float(self.yaw_provider() or 0)
                except Exception:
                    yaw = 0
            calls.append(lambda: self.robot.move_head(head[0], head[1], yaw))
        if arms and "ARMS" not in skip:
            calls.append(lambda: self.robot.move_arms(*arms))
        for call in calls:
            try:
                ok = (call() is True) and ok
            except Exception:
                ok = False
        self.last = moment
        return ok
