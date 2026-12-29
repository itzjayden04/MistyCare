"""Human-like reactions while Aisty works (owner requirement 6).

Each moment maps to a face, an LED state from ``led_scheme`` and a small
head/arm gesture. Gestures never drive the wheels.

Where Misty has a fitting built-in action or sound (robot/builtins.py) that is
used; the gesture in REACTIONS is then only the fallback. Three things stay ours:
the light always shows AIstyCARE's own colour, Aisty keeps still while it
listens, and alerts keep their steady red light.
"""

import threading

from assistant import led_scheme
from robot.builtins import ACTIONS

# Kept for callers/tests that refer to colours directly.
IDLE_LED = led_scheme.SCHEME["IDLE"][0]
LISTENING_LED = led_scheme.SCHEME["LISTENING"][0]
WORKING_LED = led_scheme.SCHEME["WORKING"][0]
ALERT_LED = led_scheme.SCHEME["ALERT"][0]

# moment: (expression, LED state, head (pitch, roll, yaw) or None, arms (left, right) or None)
REACTIONS = {
    "IDLE": ("NEUTRAL", "IDLE", (0, 0, 0), (90, 90)),
    "WAKE": ("HAPPY", "LISTENING", (-10, 0, 0), (90, -20)),        # look up, wave right arm
    "WAKE_GREET": ("HAPPY", "THINKING", (-10, 0, 0), (90, -20)),   # answering "Hello Aisty" (not yet listening)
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
    "PONDERING": ("CURIOUS", "THINKING", (-15, 0, 15), None),      # waiting for the AI's answer
    "BEDTIME": ("SLEEPY", "IDLE", (10, 0, 0), (90, 90)),
    "SMILE_BACK": ("LOVE", "WORKING", (0, -10, 0), (40, 40)),
}

# moment: (built-in action or None, built-in sound or None, when it happens). Sounds are only
# for moments without speech, and are silent in quiet hours.
BUILTIN = {
    "WAKE": ("hi", None, "Aisty wakes up"),
    "WAKE_GREET": ("hi", None, "Someone says \"Hello Aisty\""),
    "PONDERING": ("think", None, "Waiting for the AI's answer"),
    "NOT_UNDERSTOOD": ("oops", None, "Aisty didn't catch what was said"),
    "PAUSED": ("surprise", None, "Something more important interrupts a task"),
    "JOKE": ("cute", None, "Telling a joke or starting a game"),
    "SMILE_BACK": ("cute", "s_Joy.wav", "The camera sees a smile"),
    "GREET_FRIEND": ("hug", None, "Greeting someone, family messages, daily check-in"),
    "CELEBRATE": ("party", None, "A good game score, the water goal, a finished exercise"),
    "WORRIED": ("concerned", None, "Someone looks upset, or a request can't be done safely"),
    "SAD": ("sad", None, "Aisty has to say no to something nice"),
    "ERROR": ("oops", None, "Something went wrong"),
    "BEDTIME": ("sleep", "s_Sleepy.wav", "Aisty goes to rest"),
}
# Shown on the dashboard next to BUILTIN: triggers outside the moments above.
OTHER_TRIGGERS = [
    {"when": "The head or chin is stroked again soon after", "action": None, "sound": "s_Love.wav"},
    {"when": "A bumper is hit again soon after", "action": None, "sound": "s_PhraseOwOwOw.wav"},
    {"when": "The AI picks one that fits its answer", "action": "any friendly one", "sound": None},
]
HOLD_S = 1.0  # keep the last pose of a built-in action this long before relaxing


class ReactionEngine:

    def __init__(self, robot, charging_provider=None, led_override=None):
        self.robot = robot
        self.charging_provider = charging_provider  # kept for compatibility; no longer hides the LED
        self.led_override = led_override  # maps an LED state to another (e.g. stay blue while awake)
        self.last = None
        self.led_state = None
        self.yaw_provider = None  # keeps the head turned towards the person during gestures
        # Body parts another task is using right now ("HEAD", "ARMS"): gestures leave them alone
        # so Aisty can e.g. tell a joke while it follows someone (2026-12-09).
        self.held_parts_provider = None
        self.quiet_provider = None      # True = no sounds (quiet hours)
        self.speaking_provider = None   # True = Aisty is talking, so no sounds over it
        self._lock = threading.Lock()
        self._timer = None
        self._playing = None            # built-in action still running
        self._serial = 0                # counts moments, to see if a newer one started

    # ------------------------------------------------------------------
    # Built-in actions and sounds
    # ------------------------------------------------------------------

    def _held(self):
        try:
            return set(self.held_parts_provider() or ()) if self.held_parts_provider is not None else set()
        except Exception:
            return set()

    @staticmethod
    def _ask(provider):
        try:
            return bool(provider and provider())
        except Exception:
            return False

    def _start(self, name, settle_face):
        """Start a built-in action, put AIstyCARE's light back, and tidy up when it ends."""
        player = getattr(self.robot, "play_action", None)
        if name not in ACTIONS or not callable(player):
            return False
        with self._lock:
            if self._playing == name:
                return True  # already doing it
        try:
            if player(name) is not True:
                return False
        except Exception:
            return False
        with self._lock:
            if self._timer is not None:
                self._timer.set()
            self._playing = name
            serial = self._serial
            timer = self._timer = threading.Event()  # set = cancelled
        if self.led_state:
            led_scheme.apply(self.robot, self.led_state)
        threading.Thread(target=lambda: timer.wait(ACTIONS[name][2] + HOLD_S)
                         or self._settle(timer, serial, settle_face), daemon=True).start()
        return True

    def _settle(self, timer, serial, settle_face):
        """A built-in action ended: right light again, and the newest moment's pose (or relax)."""
        with self._lock:
            if self._timer is not timer:
                return
            self._timer = self._playing = None
            newer = self._serial != serial
        try:
            if self.led_state:
                led_scheme.apply(self.robot, self.led_state)
            expression, _, head, arms = REACTIONS.get(self.last) or REACTIONS["IDLE"]
            if not newer:
                head, arms = (0, 0, 0), (90, 90)
            if newer or settle_face:
                self.robot.set_expression(expression if newer else "NEUTRAL")
            self._pose(head, arms, self._held())
        except Exception:
            pass  # only tidying up

    def _pose(self, head, arms, skip):
        ok = True
        if head and "HEAD" not in skip:
            yaw = head[2]
            if self.yaw_provider is not None and yaw == 0:
                try:
                    yaw = float(self.yaw_provider() or 0)
                except Exception:
                    yaw = 0
            ok = self.robot.move_head(head[0], head[1], yaw) is True
        if arms and "ARMS" not in skip:
            ok = self.robot.move_arms(*arms) is True and ok
        return ok

    def busy_reason(self):
        """Why a built-in action should not start now, or None."""
        if self.last == "LISTENING":
            return "Aisty is listening"
        if self.last in ("ALERT", "PANIC"):
            return "Aisty is handling an alert"
        if self._held() & {"HEAD", "ARMS"}:
            return "Aisty is using its head or arms for a task"
        return None

    def play_action(self, name, force=False):
        """A built-in action on its own (AI's choice, a celebration, a dashboard button)."""
        if not force and self.busy_reason():
            return False
        return self._start(name, settle_face=True)

    def play_sound(self, name):
        """A built-in sound, unless Aisty is talking, listening or it is quiet hours."""
        if self.last == "LISTENING" or self._ask(self.speaking_provider) or self._ask(self.quiet_provider):
            return False
        player = getattr(self.robot, "play_sound", None)
        try:
            return callable(player) and player(name) is True
        except Exception:
            return False

    def cancel(self):
        with self._lock:
            if self._timer is not None:
                self._timer.set()
            self._timer = self._playing = None

    def _charging(self):
        try:
            return bool(self.charging_provider and self.charging_provider())
        except Exception:
            return False

    def react(self, moment, skip=None, builtin=True):
        """Face, light and gesture for a moment; ``skip`` = body parts not to move.

        builtin=False: a movement follows straight away, so no built-in action now."""
        if skip is None:
            skip = self._held()
        skip = set(skip or ())
        reaction = REACTIONS.get(moment)
        if reaction is None or self.robot is None:
            return False
        expression, led_state, head, arms = reaction
        ok = True
        if self.led_override is not None:
            led_state = self.led_override(led_state) or led_state
        self.led_state = led_state
        self.last = moment
        with self._lock:
            self._serial += 1
        action, sound, _ = BUILTIN.get(moment, (None, None, None))
        if builtin and sound:
            self.play_sound(sound)
        if builtin and action and not skip & {"HEAD", "ARMS"} and self._start(action, settle_face=False):
            return True
        for call in (lambda: self.robot.set_expression(expression),
                     lambda: led_scheme.apply(self.robot, led_state),
                     lambda: self._pose(head, arms, skip)):
            try:
                ok = (call() is True) and ok
            except Exception:
                ok = False
        return ok
