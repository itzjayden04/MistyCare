"""Misty's chest LED: the robot's own meanings, and MistyCare's colours that avoid them.

Misty II's firmware already uses (owner's list, 2026-12-07):
  blue pulsing   - recording audio / listening for its own wake word
  orange pulsing - charging; orange solid - fully charged on the charger
  green solid / green x3 blinks - face training progress / success
  yellow solid / yellow x3 blinks - no face / more than one face in training
  red x3 blinks  - face training failed
  white blinking - system software update

MistyCare keeps those meanings where they match (blue = listening) and picks
bright, daytime-visible colours for everything else. No dim white is used.
Misty switches its own blue light on whenever it records, so MistyCare puts
its colour back right after each recording starts. During face training
MistyCare leaves the LED alone so Misty's training colours show.
"""

# state: (rgb, second rgb or None, pattern, period_ms, meaning)
# pattern: SOLID, BREATHE (slow fade between colours) or BLINK.
SCHEME = {
    "IDLE": ((120, 0, 255), (30, 0, 70), "BREATHE", 3000, "Resting: say \"Hello Misty\" to wake it (purple, slow breathe)"),
    "LISTENING": ((0, 80, 255), (0, 10, 60), "BREATHE", 900, "Awake: takes commands without \"Hello Misty\", also while doing tasks; rests after 10 quiet minutes (blue pulse)"),
    "THINKING": ((0, 220, 220), None, "SOLID", 0, "Thinking, only while resting, e.g. a scheduled task (cyan); while awake Misty stays blue"),
    "WORKING": ((0, 200, 60), None, "SOLID", 0, "Doing a scheduled task while resting (green); while awake Misty stays blue"),
    "REMINDER": ((255, 0, 160), (60, 0, 40), "BREATHE", 1200, "Reminder or health task (magenta pulse)"),
    "PAUSED": ((255, 0, 160), None, "SOLID", 0, "Task paused for something more important (magenta)"),
    "LOW_BATTERY": ((255, 200, 0), (60, 45, 0), "BREATHE", 1500, "Battery low, please charge (yellow pulse)"),
    "ALERT": ((255, 0, 0), (40, 0, 0), "BLINK", 400, "Safety alert: fall, smoke, help request (fast red flash)"),
    "ERROR": ((255, 0, 0), None, "SOLID", 0, "Robot or system fault (solid red)"),
    "OFF": ((0, 0, 0), None, "SOLID", 0, "Assistant stopped"),
}

NATIVE = [
    ("Blue", "Pulsing", "Recording audio or listening for Misty's own wake word"),
    ("Orange", "Pulsing", "Powered on and charging"),
    ("Orange", "Solid", "Fully charged while on the charger"),
    ("Green", "Solid", "Face detection complete during face training"),
    ("Green", "Blinks 3 times", "Face training finished successfully"),
    ("Yellow", "Solid", "Cannot detect a face during face training"),
    ("Yellow", "Blinks 3 times", "More than one face during face training"),
    ("Red", "Blinks 3 times", "Face training failed"),
    ("White", "Blinking", "System software update"),
]


def legend():
    """Both lists, for the dashboard Help page."""
    return {
        "mistycare": [
            {"state": state, "rgb": list(rgb), "pattern": pattern.lower(), "meaning": meaning}
            for state, (rgb, _, pattern, _, meaning) in SCHEME.items()
        ],
        "native": [{"colour": c, "behaviour": b, "meaning": m} for c, b, m in NATIVE],
    }


def apply(robot, state):
    """Show a scheme state on the robot. Uses an LED animation when the robot supports it."""
    rgb, rgb2, pattern, period, _ = SCHEME[state]
    animate = getattr(robot, "set_led_pattern", None)
    if pattern != "SOLID" and callable(animate):
        try:
            if animate(rgb, rgb2 or (0, 0, 0), pattern, period) is True:
                return True
        except Exception:
            pass
    return robot.set_led(*rgb) is True
