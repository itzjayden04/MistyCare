# ==========================================
# AISTYCARE - PERCEPTION: ONE PICTURE OF THE WORLD FROM ALL SENSORS
# Owner request 2026-12-09: "smart handling of sensory information and
# reaction / further action"; "Aisty can recognise things with the camera".
# ==========================================

"""Puts everything Aisty senses together and decides what to do about it.

Inputs (all always on):
- faces (who is there) and Aisty's on-board object detector (what is there:
  person, chair, cup, cat, ... in real time, no pictures over Wi-Fi),
- the camera checks (posture, mood) from VisionService,
- distance and drop-off sensors, hazard state, touch, bumpers, battery.

Outputs:
- ``snapshot()`` / ``describe()``: what Aisty perceives now (dashboard, "what do you see?"),
- ``context()``: the same facts plus Aisty's abilities for DeepSeek, so the AI
  never says "I have no camera" or "I have no patrol mode",
- ``step()``: reactions with cool-downs, like a pet would:
  * someone Aisty knows appears -> greets them by name (once per 30 min),
  * a person appears while Aisty roams -> stops wandering and looks at them,
  * a cat or dog appears -> says hello to it (once per 10 min),
  * Aisty's own safety system stops the wheels -> says what happened,
  * a lot of touching while resting -> happy face.
  Nothing is spoken while Aisty is talking, listening or doing a task.
"""

import threading
import time

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger

logger = setup_logger("AIstyCARE.Perception")

GREET_KNOWN_S = 30 * 60
PERSON_LOOK_S = 120
ANIMAL_S = 10 * 60
HAZARD_SAY_S = 60
ANIMALS = ("cat", "dog", "bird", "horse", "sheep", "cow")
ABILITIES = (
    "You are Aisty, a real home robot, and these are your real abilities: a camera that recognises "
    "faces and everyday objects (people, chairs, cups, pets, ...) in real time and checks for falls; "
    "distance and drop-off sensors all around; touch sensors on your head and chin; bumpers; a "
    "microphone array that hears which direction a voice comes from; wheels, a head and two arms. "
    "You have a patrol mode in which you wander around the home by yourself while resting, and you can "
    "look for a person and go over to them, come to the user, follow them and shake hands. The robot "
    "software runs those when the user asks, so never say you lack them. Only describe what the live "
    "sensor summary below says; if it doesn't mention something, say you can't see it right now."
)


class PerceptionService:

    def __init__(self, sensors, robot=None, pet=None, vision=None, motion=None, say=None,
                 busy_provider=None, battery_provider=None, interval=1.0, clock=None):
        self.sensors = sensors
        self.robot = robot
        self.pet = pet
        self.vision = vision
        self.motion = motion
        self.say = say or (lambda text: None)
        self.busy_provider = busy_provider
        self.battery_provider = battery_provider
        self.interval = interval
        self._clock = clock or time.monotonic
        self._stop = threading.Event()
        self._thread = None
        self._said = {}            # cool-down key -> time
        self._person_gone_since = None
        self._hazard_stopped = False
        self.events = []           # what Aisty noticed and did, newest last
        self.enabled = True

    # ------------------------------------------------------------------
    # What Aisty perceives
    # ------------------------------------------------------------------

    def _call(self, name, *args, default=None):
        method = getattr(self.sensors, name, None) if self.sensors is not None else None
        try:
            return method(*args) if callable(method) else default
        except Exception:
            return default

    def snapshot(self):
        face = self._call("recent_face", 3.0)
        objects = self._call("recent_objects", default={}) or {}
        front = self._call("clearance", "front")
        back = self._call("clearance", "back")
        hazard = getattr(self.sensors, "hazard", None)
        battery = None
        if self.battery_provider is not None:
            try:
                battery = self.battery_provider()
            except Exception:
                battery = None
        vision = self.vision.get_status() if self.vision is not None else {}
        last = vision.get("last") or {}
        now = self._clock()
        touched = [p for p, (on, t) in dict(getattr(self.sensors, "touch", {}) or {}).items() if now - t <= 10]
        bumped = [p for p, (on, t) in dict(getattr(self.sensors, "bump", {}) or {}).items() if now - t <= 10]
        return {
            "face": ({"name": face.get("label"), "bearing": round(face.get("bearing", 0.0))} if face else None),
            "objects": [{"label": k, "confidence": v.get("confidence"), "seconds_ago": v.get("age")}
                        for k, v in objects.items()],
            "front_m": front, "back_m": back,
            "hazard": bool(hazard and hazard.get("drive_stopped") and now - hazard.get("time", -1e9) <= 10),
            "touched": touched, "bumped": bumped,
            "battery": battery,
            "posture": last.get("posture"), "mood": last.get("mood"),
            "camera_checks": bool(vision.get("running")),
            "sensor_feed": bool(getattr(self.sensors, "connected", False)),
        }

    @staticmethod
    def _list(words):
        words = list(words)
        if len(words) <= 1:
            return "".join(words)
        return ", ".join(words[:-1]) + " and " + words[-1]

    def describe(self, snap=None):
        """A short spoken answer to "what do you see?"."""
        snap = snap or self.snapshot()
        if not snap["sensor_feed"]:
            return "My sensors aren't connected right now, so I can't tell what's around me."
        parts = []
        things = [o["label"] for o in snap["objects"] if o["label"] != "person"][:5]
        person = snap["face"] or any(o["label"] == "person" for o in snap["objects"])
        if snap["face"] and snap["face"]["name"] and snap["face"]["name"] != "unknown person":
            parts.append(f"I can see {snap['face']['name']}")
        elif person:
            parts.append("I can see a person")
        if things:
            articles = [("an " if t[0] in "aeiou" else "a ") + t for t in things]
            parts.append(("and " if parts else "I can see ") + self._list(articles))
        sentence = (" ".join(parts) + ".") if parts else "I don't see anyone or anything I recognise right now."
        front = snap["front_m"]
        if front == 0.0:
            sentence += " There's a drop-off in front of me."
        elif front is not None:
            sentence += (" Something is close in front of me." if front < 0.5
                         else f" The way ahead is clear for about {front:.1f} metres.")
        return sentence

    def context(self):
        """Abilities + live facts for the AI prompt."""
        snap = self.snapshot()
        patrol = "on" if (self.motion is not None and self.motion.enabled) else "off"
        facts = [f"Patrol mode is {patrol}."]
        if snap["sensor_feed"]:
            facts.append("Live sensors: " + self.describe(snap))
            if snap["posture"]:
                facts.append(f"The person's posture looks {snap['posture']}.")
            if snap["hazard"]:
                facts.append("Your safety system just stopped your wheels.")
        else:
            facts.append("Your sensors are not connected right now.")
        battery = snap["battery"] or {}
        if battery.get("charge_percent") is not None:
            facts.append(f"Battery {battery['charge_percent']}%" + (", on the charger." if battery.get("is_charging") else "."))
        return ABILITIES + " " + " ".join(facts)

    # ------------------------------------------------------------------
    # Reactions
    # ------------------------------------------------------------------

    def _busy(self):
        try:
            return bool(self.busy_provider and self.busy_provider())
        except Exception:
            return True

    def _ready(self, key, cooldown, now):
        if now - self._said.get(key, -1e9) < cooldown:
            return False
        self._said[key] = now
        return True

    def _note(self, text):
        self.events = (self.events + [{"time": time.strftime("%H:%M:%S"), "text": text}])[-20:]
        logger.info("Perception: %s", text)

    def _express(self, name):
        method = getattr(self.robot, "set_expression", None)
        if callable(method):
            try:
                method(name)
            except Exception as exc:
                handle_error("Perception", exc)

    def step(self):
        """One look at the world; returns the reactions it chose (for tests)."""
        if not self.enabled or self.sensors is None:
            return []
        now = self._clock()
        done = []
        busy = self._busy()
        face = self._call("recent_face", 2.0)
        person = face or self._call("recent_person", 2.0)
        objects = self._call("recent_objects", 3.0, default={}) or {}

        # Someone appears.
        if person:
            first_sight = self._person_gone_since is not None and now - self._person_gone_since >= 30
            self._person_gone_since = None
            name = face.get("label") if face else None
            if name and name != "unknown person" and not busy and self._ready(f"greet:{name}", GREET_KNOWN_S, now):
                self._express("HAPPY")
                self.say(f"Hi {name}!")
                self._note(f"saw {name} and said hello")
                done.append("greet")
            elif self.pet is not None and getattr(self.pet, "mode", "") == "PATROL" \
                    and self._ready("person_look", PERSON_LOOK_S, now):
                self.pet.pause_patrol()  # a pet stops wandering to look at you
                angle = self.pet._person_angle() if hasattr(self.pet, "_person_angle") else None
                if angle is not None:
                    self.pet.look(yaw=angle)
                self._express("LOVE")
                self._note("stopped wandering to look at a person")
                done.append("look_at_person")
            elif first_sight and not busy and self._ready("person_look", PERSON_LOOK_S, now):
                self._express("LOVE")
                self._note("noticed someone")
                done.append("noticed")
        elif self._person_gone_since is None:
            self._person_gone_since = now

        # Animals.
        for label in objects:
            if label in ANIMALS and not busy and self._ready(f"animal:{label}", ANIMAL_S, now):
                self._express("HAPPY")
                self.say(f"Oh, hello little {label}!")
                self._note(f"saw a {label}")
                done.append("animal")
                break

        # Aisty's own safety system stopped the wheels.
        hazard = getattr(self.sensors, "hazard", None)
        stopped = bool(hazard and hazard.get("drive_stopped") and now - hazard.get("time", -1e9) <= 5)
        if stopped and not self._hazard_stopped:
            where = ", ".join((hazard.get("distance") or []) + (hazard.get("bump") or [])) or "a sensor"
            self._note(f"safety stop ({where})")
            moving = self.pet is not None and getattr(self.pet, "mode", "IDLE") != "IDLE"
            if moving and not busy and self._ready("hazard", HAZARD_SAY_S, now):
                self.say("Something is in my way, so I stopped.")
                done.append("hazard")
        self._hazard_stopped = stopped
        return done

    # ------------------------------------------------------------------
    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return {"success": True}
        self._stop.clear()

        def loop():
            while not self._stop.is_set():
                try:
                    self.step()
                except Exception as exc:
                    handle_error("Perception", exc)
                self._stop.wait(self.interval)

        self._thread = threading.Thread(target=loop, name="MistyPerception", daemon=True)
        self._thread.start()
        return {"success": True}

    def stop(self):
        self._stop.set()

    def get_status(self):
        snap = self.snapshot()
        return {"module": "Perception", "enabled": self.enabled,
                "running": bool(self._thread and self._thread.is_alive()),
                "now": self.describe(snap), "snapshot": snap, "noticed": self.events[-10:]}
