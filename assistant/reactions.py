"""Human-like reactions while Misty works (owner requirement 6).

Each moment in an interaction maps to a face, an LED colour and a small
head/arm gesture. Gestures never drive the wheels, so they are safe while
the robot is on a table or charger. Colours follow the owner's scheme:
dim white = waiting for "Hello Misty", blue = listening to the user,
green = working on a task (still listening for "Hello Misty").
"""

IDLE_LED = (40, 40, 40)
LISTENING_LED = (0, 90, 255)
WORKING_LED = (0, 180, 60)
ALERT_LED = (255, 60, 0)

# moment: (expression, led, head (pitch, roll, yaw) or None, arms (left, right) or None)
REACTIONS = {
    "IDLE": ("NEUTRAL", IDLE_LED, (0, 0, 0), (90, 90)),
    "WAKE": ("HAPPY", LISTENING_LED, (-10, 0, 0), (90, -20)),     # look up, wave right arm
    "LISTENING": ("CURIOUS", LISTENING_LED, (-5, 12, 0), (90, 90)),  # head tilt
    "THINKING": ("CURIOUS", WORKING_LED, (-15, 0, 15), None),        # glance up and aside
    "WORKING": ("NEUTRAL", WORKING_LED, (0, 0, 0), (90, 90)),
    "SPEAKING": ("HAPPY", WORKING_LED, (-5, 0, 0), (70, 70)),
    "JOKE": ("LOVE", WORKING_LED, (0, -10, 0), (40, 40)),           # playful arms
    "STORY": ("HAPPY", WORKING_LED, (-5, 5, 0), (70, 70)),
    "REMINDER": ("CURIOUS", WORKING_LED, (-10, 0, 0), (90, 60)),
    "DONE": ("HAPPY", IDLE_LED, (0, 0, 0), (90, 90)),
    "PAUSED": ("CURIOUS", ALERT_LED, (0, 15, 0), None),
    "RESUMED": ("HAPPY", WORKING_LED, (0, 0, 0), None),
    "NOT_UNDERSTOOD": ("CURIOUS", LISTENING_LED, (0, -15, 0), None),
    "ALERT": ("CURIOUS", ALERT_LED, (-10, 0, 0), (90, 90)),
    "LOW_BATTERY": ("SLEEPY", ALERT_LED, (10, 0, 0), (90, 90)),     # droopy head
}


class ReactionEngine:

    def __init__(self, robot):
        self.robot = robot
        self.last = None

    def react(self, moment):
        reaction = REACTIONS.get(moment)
        if reaction is None or self.robot is None:
            return False
        expression, led, head, arms = reaction
        ok = True
        for call in (
            lambda: self.robot.set_expression(expression),
            lambda: self.robot.set_led(*led),
            (lambda: self.robot.move_head(*head)) if head else None,
            (lambda: self.robot.move_arms(*arms)) if arms else None,
        ):
            if call is None:
                continue
            try:
                ok = (call() is True) and ok
            except Exception:
                ok = False
        self.last = moment
        return ok
