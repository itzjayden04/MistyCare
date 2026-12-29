# ==========================================
# AISTYCARE - PET-LIKE AUTONOMOUS BEHAVIOUR
# Owner request 2026-12-08
# ==========================================

"""Aisty behaves like a pet instead of a command-only robot.

Behaviours (all safety-gated, all optional):
- turn_to_voice: when someone says "Hello Aisty", Aisty turns its head, and
  its body if needed, towards where the voice came from.
- look_at_person: while awake, Aisty keeps its head pointed at the face it sees.
- approach: "come here" - turn towards the person and roll closer in short
  steps, stopping about 0.75 m away or at any obstacle.
- follow: "follow me" - keep facing the person and keep about 0.75 m away until
  told to stop or the person is lost for 20 s.
- handshake: "shake my hand" - face the person and hold out the right arm.
- find_person (2026-12-09): "find someone" - look around with the head, then
  turn in 45 degree steps, until a face or a person (Aisty's on-board object
  detector) is seen; then go over to them.
- idle life: while awake and idle, small random glances and head tilts, and a
  look towards new voices.
- patrol mode (2026-12-08): while resting and idle, Aisty wanders in curves for
  20-40 s, then pauses 30-90 s; it curves towards open space, turns away from
  obstacles and drop-offs, and stops the moment someone calls it.

Safety (on top of the robot's 20 % speed cap and 1.5 s auto-stop):
- every wheel step re-checks live distance and drop-off sensors
  (front > 0.75 m to drive forward, >= 0.25 m to turn in place);
- unknown sensor data = no driving; never while charging or during an alert;
- any "stop", "stay" or safety alert ends approach/follow at once;
- each behaviour has a hard time limit and always ends with a stop.
"""

import random
import threading
import time

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger

logger = setup_logger("AIstyCARE.Pet")

# Turning in place doesn't move Aisty forward, so only something practically touching
# the front blocks it (owner 2026-12-09: with 0.25 m Aisty refused every turn next to
# furniture and its tracks never moved). Aisty's bumpers and hazard stop still apply.
TURN_CLEARANCE_M = 0.05
BACK_UP_CLEARANCE_M = 0.25  # room needed behind to reverse a little
FOLLOW_DISTANCE_M = 0.75  # open space reads 0.8-0.9 m on the real robot
FOLLOW_TIMEOUT_S = 20
MIN_ROAM_M = 0.5     # patrol: closer than this -> stop and turn away
CRUISE_M = 1.0       # patrol: closer than this -> curve towards the open side
HEAD_YAW_LIMIT = 60
HEAD_ONLY_DEG = 25   # voices closer to straight ahead than this: just turn the head
# Aisty reports where voices come from as 0-360 degrees (peak of its polar
# voice map). Which angle is "straight ahead" must be confirmed on the owner's
# robot (python -m tests.hardware_misty_manual doa);
# the convention below can be changed in .env (DOA_FRONT_DEGREES, DOA_LEFT_IS_POSITIVE).
DEFAULT_DOA_FRONT = 90.0


def wrap(angle):
    """Normalise to -180..180."""
    return (angle + 180.0) % 360.0 - 180.0


class PetBehaviour:

    def __init__(self, robot, sensors, motion=None, say=None, busy_provider=None, safety_provider=None,
                 doa_front=DEFAULT_DOA_FRONT, doa_left_positive=True, face_left_positive=True,
                 sleep=None, monotonic=None, rng=None):
        self.robot = robot
        self.sensors = sensors
        self.motion = motion
        self.say = say or (lambda text: None)
        self.busy_provider = busy_provider
        self.safety_provider = safety_provider
        self.doa_front = float(doa_front)
        self.doa_sign = 1.0 if doa_left_positive else -1.0
        self.face_sign = 1.0 if face_left_positive else -1.0
        self._sleep = sleep or time.sleep
        self._mono = monotonic or time.monotonic
        self._rng = rng or random.Random()
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self.mode = "IDLE"           # IDLE, APPROACH, FOLLOW, HANDSHAKE, TURNING, SEARCH
        self.head_yaw = 0.0
        self.head_pitch = -5.0
        self.enabled = True
        self._next_idle = 0.0
        self.log = []
        # patrol mode (roaming)
        self._drive_lock = threading.RLock()
        self._patrol_stop = threading.Event()
        self._patrol_thread = None
        self._phase, self._phase_until, self._drift = "REST", 0.0, 0.0
        self._manual_at = 0.0
        self.play_sound = None  # built-in sound for touches and bumps when nothing is said
        self._last_touch = self._last_touch_words = self._last_bump_words = -1e9

    # ------------------------------------------------------------------
    # Safety helpers
    # ------------------------------------------------------------------

    def _unsafe(self, requested=True):
        """Why Aisty may not drive now, or None. Self-chosen driving also needs patrol mode."""
        alert = getattr(self.motion, "alert_provider", None) if self.motion else None
        for provider in (self.safety_provider, alert):
            try:
                if provider and provider():
                    return "a safety alert is active"
            except Exception:
                return "unknown"
        if not requested and self.motion is not None and not self.motion.enabled:
            return "autonomous movement is switched off"
        charging = getattr(self.motion, "charging_provider", None) if self.motion else None
        try:
            if charging and charging():
                return "Aisty is on its charger"
        except Exception:
            return "unknown"
        return None

    def _clear(self, direction, need):
        value = self.sensors.clearance(direction) if self.sensors else None
        return value is not None and value >= need, value

    def _drive(self, linear, angular, min_speed=0.0):
        """Send one drive command: direction (-1..1) times the speed setting (curves allowed)."""
        speed = max(min_speed, self.motion.speed if self.motion is not None else 0.6)
        clip = lambda v: max(-1.0, min(1.0, float(v)))
        return self.robot.move(round(clip(linear) * speed, 3), round(clip(angular) * speed, 3))

    def cancel(self):
        """Stop approach/follow/turning/roaming immediately ("stop", "stay", alerts)."""
        self._cancel.set()
        self._phase, self._phase_until = "REST", self._mono() + 60  # "stay" means stay a while
        try:
            self.robot.stop()
        except Exception:
            pass
        self.mode = "IDLE"

    def _note(self, text):
        self.log = (self.log + [text])[-30:]
        logger.info("Pet: %s", text)

    # ------------------------------------------------------------------
    # Turning by an angle (closed loop on the IMU when available)
    # ------------------------------------------------------------------

    def turn_by(self, degrees, timeout=6.0, requested=True):
        """Turn in place by roughly ``degrees`` (+ = left). Returns True if done."""
        degrees = max(-180.0, min(180.0, float(degrees)))
        if abs(degrees) < 8:
            return True
        reason = self._unsafe(requested)
        ok, clearance = self._clear("front", TURN_CLEARANCE_M)
        if reason or not ok:
            self._note(f"turn skipped: {reason or f'front {clearance}'}")
            return False
        start_yaw = self.sensors.yaw if self.sensors else None
        direction = 1.0 if degrees > 0 else -1.0
        deadline = self._mono() + timeout
        previous, self.mode = self.mode, ("TURNING" if self.mode == "IDLE" else self.mode)
        try:
            while self._mono() < deadline and not self._cancel.is_set():
                if start_yaw is not None and self.sensors.yaw is not None:
                    turned = wrap(self.sensors.yaw - start_yaw)
                    if abs(turned) >= abs(degrees) - 8:
                        return True
                ok, _ = self._clear("front", TURN_CLEARANCE_M)
                if not ok:
                    return False
                self._drive(0.0, direction, min_speed=0.5)  # turning slower than this barely moves
                self._sleep(0.3)
                if start_yaw is None:  # no IMU: open loop, ~45 degrees per 0.6 s at the speed cap
                    self._sleep(abs(degrees) / 75.0)
                    return True
            return False
        finally:
            self.robot.stop()
            self.mode = "IDLE" if self._cancel.is_set() else previous

    # ------------------------------------------------------------------
    # Behaviours
    # ------------------------------------------------------------------

    def voice_angle(self):
        """Relative angle (+ = left) of the latest voice, or None."""
        degree = self.sensors.recent_speech() if self.sensors else None
        if degree is None:
            return None
        return wrap((degree - self.doa_front) * self.doa_sign)

    def turn_to_voice(self):
        angle = self.voice_angle()
        if angle is None:
            return False
        self._cancel.clear()
        if abs(angle) <= HEAD_ONLY_DEG:
            self.look(yaw=angle)
            self._note(f"looked towards voice ({angle:.0f} deg)")
            return True
        # Like a pet: glance first, then turn the whole body and look straight on.
        self.look(yaw=max(-HEAD_YAW_LIMIT, min(HEAD_YAW_LIMIT, angle)))
        if self.turn_by(angle, requested=False):  # turning its body by itself needs patrol mode
            self.look(yaw=0)
            self._note(f"turned towards voice ({angle:.0f} deg)")
            return True
        self._note(f"voice at {angle:.0f} deg: could not turn safely, looking with the head only")
        return False

    def look(self, yaw=0.0, pitch=-5.0, roll=0.0):
        self.head_yaw = max(-HEAD_YAW_LIMIT, min(HEAD_YAW_LIMIT, float(yaw)))
        self.head_pitch = pitch
        return self.robot.move_head(pitch, roll, self.head_yaw)

    def look_at_person(self):
        """One tracking step: keep the head on the face Aisty sees."""
        face = self.sensors.recent_face() if self.sensors else None
        if face is None:
            return False
        bearing = face["bearing"] * self.face_sign
        if abs(bearing) < 3 and abs(face["elevation"]) < 3:
            return True  # already centred; don't send a head command
        self.head_yaw = max(-HEAD_YAW_LIMIT, min(HEAD_YAW_LIMIT, self.head_yaw + 0.6 * bearing))
        # Aisty's head pitch is negative when looking up; elevation is positive above centre.
        self.head_pitch = max(-25, min(20, self.head_pitch - 0.5 * face["elevation"]))
        self.robot.move_head(self.head_pitch, 0, self.head_yaw)
        return True

    def face_person(self, requested=True):
        """Turn the body so the person is straight ahead (head back to centre)."""
        face = self.sensors.recent_face() if self.sensors else None
        if face is not None:
            target = self.head_yaw + face["bearing"] * self.face_sign
        else:
            target = self.voice_angle()
            if target is None:
                target = self.head_yaw
        if abs(target) > 15:
            self.turn_by(target, requested=requested)
        self.look(yaw=0)
        return True

    def approach(self, max_steps=6, requested=True):
        """'Come here': face the person, then roll closer in short checked steps."""
        reason = self._unsafe(requested)
        if reason:
            return {"success": False, "reason": reason}
        self._cancel.clear()
        self.mode = "APPROACH"
        try:
            self.face_person(requested)
            steps = 0
            while steps < max_steps and not self._cancel.is_set():
                if self._unsafe(requested):
                    break
                _, distance = self._clear("front", FOLLOW_DISTANCE_M)
                if distance is None or distance == 0.0:
                    reason = "no distance reading" if distance is None else "drop-off ahead"
                    return {"success": steps > 0, "reason": reason, "steps": steps}
                if distance <= FOLLOW_DISTANCE_M:
                    return {"success": True, "reason": "arrived", "steps": steps}
                self._drive(1.0, 0.0)
                self._sleep(0.8)
                self.robot.stop()
                steps += 1
                self.look_at_person()
            return {"success": steps > 0, "reason": "step limit", "steps": steps}
        finally:
            self.robot.stop()
            self.mode = "IDLE"

    def _person_angle(self):
        """Relative angle (+ = left) of a person Aisty sees: a face first, else a detected person."""
        face = self.sensors.recent_face() if self.sensors else None
        if face is not None:
            return self.head_yaw + face["bearing"] * self.face_sign
        finder = getattr(self.sensors, "recent_person", None)
        person = finder() if callable(finder) else None
        if person is not None:
            bearing = person.get("bearing")
            return self.head_yaw + (bearing * self.face_sign if isinstance(bearing, (int, float)) else 0.0)
        return None

    def find_person(self, requested=True, max_turns=7):
        """'Find someone': sweep the head, then turn 45 degrees at a time, then go over."""
        reason = self._unsafe(requested)
        if reason:
            return {"success": False, "reason": reason}
        self._cancel.clear()
        self.mode = "SEARCH"
        try:
            for step in range(max_turns + 1):
                angle = self._person_angle()
                for yaw in ((-40, 40, 0) if angle is None else ()):
                    if self._cancel.is_set():
                        return {"success": False, "reason": "cancelled"}
                    self.look(yaw=yaw)
                    self._sleep(0.9)  # give the detectors a moment
                    angle = self._person_angle()
                    if angle is not None:
                        break
                if angle is not None:
                    self.say("There you are!")
                    if abs(angle) > 15:
                        self.turn_by(angle, requested=requested)
                    self.look(yaw=0)
                    self.mode = "IDLE"
                    went = self.approach(requested=requested)
                    return {"success": True, "reason": f"found, {went.get('reason', 'done')}", "turns": step}
                if self._cancel.is_set():
                    return {"success": False, "reason": "cancelled"}
                if step < max_turns and not self.turn_by(45, timeout=4, requested=requested):
                    self.say("I can't turn safely here.")
                    return {"success": False, "reason": "could not turn safely"}
            self.say("I looked all around but I couldn't see anyone.")
            return {"success": False, "reason": "nobody found"}
        finally:
            self.robot.stop()
            self.mode = "IDLE"

    def follow(self, max_seconds=180):
        """'Follow me': stay facing the person about 1 m away."""
        reason = self._unsafe()
        if reason:
            return {"success": False, "reason": reason}
        self._cancel.clear()
        self.mode = "FOLLOW"
        started = last_seen = self._mono()
        try:
            while not self._cancel.is_set() and self._mono() - started < max_seconds:
                if self._unsafe():
                    return {"success": True, "reason": "stopped for safety"}
                person = self._person_angle()
                if person is None:
                    if self._mono() - last_seen > FOLLOW_TIMEOUT_S:
                        self.say("I lost you. I'll wait here.")
                        return {"success": True, "reason": "lost"}
                    self._sleep(0.5)
                    continue
                last_seen = self._mono()
                angle = person
                if abs(angle) > 20:
                    self.turn_by(angle, timeout=3)
                    self.look(yaw=0)
                    continue
                self.look_at_person()
                ok, distance = self._clear("front", FOLLOW_DISTANCE_M)
                if ok and distance > FOLLOW_DISTANCE_M:
                    # Curve gently towards the person instead of stopping to turn.
                    self._drive(1.0, max(-0.5, min(0.5, angle / 40.0)))
                    self._sleep(0.6)
                    self.robot.stop()
                else:
                    self._sleep(0.5)
            return {"success": True, "reason": "done"}
        finally:
            self.robot.stop()
            self.mode = "IDLE"

    def handshake(self, requested=True):
        self.mode = "HANDSHAKE"
        try:
            self.face_person(requested)
            self.robot.move_arms(90, 0)       # right arm held out
            self.say("Nice to meet you! Here's my hand.")
            self._sleep(3)
            self.robot.move_arms(90, 90)
            return {"success": True}
        finally:
            self.mode = "IDLE"

    def idle_tick(self, awake):
        """Small signs of life; called regularly by the assistant."""
        self._expire_manual()
        if not self.enabled or self.mode != "IDLE":
            return None
        try:
            if self.busy_provider and self.busy_provider():
                return None
        except Exception:
            return None
        now = self._mono()
        if awake and self.look_at_person():
            return "tracking"
        if now < self._next_idle:
            return None
        self._next_idle = now + (self._rng.uniform(15, 35) if awake else self._rng.uniform(120, 300))
        if awake:
            angle = self.voice_angle()
            if angle is not None and abs(angle) > 10:
                self.look(yaw=angle)
                return "looked at voice"
            choice = self._rng.choice(("glance", "tilt", "look_around"))
            if choice == "glance":
                self.look(yaw=self._rng.uniform(-35, 35))
            elif choice == "tilt":
                self.robot.move_head(-5, self._rng.choice((-15, 15)), self.head_yaw)
            else:
                self.look(yaw=-40)
                self._sleep(0.6)
                self.look(yaw=40)
                self._sleep(0.6)
                self.look(yaw=0)
            return choice
        self.robot.move_head(10, self._rng.choice((-10, 10)), 0)  # sleepy nod while resting
        return "sleepy"

    # ------------------------------------------------------------------
    # Patrol mode: roam the room like a pet (only while resting and idle)
    # ------------------------------------------------------------------

    def start_patrol(self, gate, interval=0.4, waiting_for=None):
        """Background loop; ``gate()`` says whether roaming is allowed right now.

        ``waiting_for()`` (optional) explains on the dashboard why Aisty isn't roaming.
        """
        self._waiting_for = waiting_for
        if self._patrol_thread is not None and self._patrol_thread.is_alive():
            return
        self._patrol_stop.clear()

        def loop():
            while not self._patrol_stop.is_set():
                try:
                    with self._drive_lock:
                        self._expire_manual()
                        allowed = self.enabled and self._safe_gate(gate)
                        if allowed and self.mode in ("IDLE", "PATROL"):
                            self.patrol_step()
                        elif self.mode == "PATROL":
                            self.robot.stop()
                            self.mode = "IDLE"
                except Exception as exc:
                    handle_error("PetBehaviour.Patrol", exc)
                    self.robot.stop()
                    self.mode = "IDLE"
                self._patrol_stop.wait(interval)
            self.robot.stop()

        self._patrol_thread = threading.Thread(target=loop, name="MistyPatrol", daemon=True)
        self._patrol_thread.start()

    def stop_patrol(self):
        self._patrol_stop.set()
        self.pause_patrol()

    def _patrol_waiting(self):
        """Why patrol isn't moving Aisty right now, or None while it roams."""
        if not self.enabled:
            return "pet behaviour is off"
        provider = getattr(self, "_waiting_for", None)
        try:
            reason = provider() if provider else None
        except Exception:
            reason = "unknown"
        if reason:
            return reason
        if self.sensors is not None and self.sensors.clearance("front") is None:
            return "no distance readings from Aisty yet"
        if self._phase == "REST" and self._mono() < self._phase_until:
            return f"resting between wanders ({round(self._phase_until - self._mono())} s)"
        return None

    @staticmethod
    def _safe_gate(gate):
        try:
            return bool(gate())
        except Exception:
            return False

    def roam_now(self, seconds=40):
        """Start a wander straight away (e.g. after "start patrol")."""
        with self._drive_lock:
            self._phase, self._phase_until = "ROAM", self._mono() + seconds
            self._cancel.clear()
        self._note("patrol: starting a wander now")

    def pause_patrol(self):
        """Stop roaming at once (someone called Aisty, or a behaviour starts)."""
        with self._drive_lock:
            if self.mode == "PATROL":
                self.robot.stop()
                self.mode = "IDLE"
            self._phase, self._phase_until = "REST", self._mono() + self._rng.uniform(20, 40)

    def patrol_step(self):
        """One roaming decision. Returns what Aisty did (for the log and tests)."""
        now = self._mono()
        if self._phase == "REST":
            if now < self._phase_until:
                return "resting"
            self._phase, self._phase_until = "ROAM", now + self._rng.uniform(20, 40)
            self._cancel.clear()
            self._note("patrol: off for a wander")
        elif now >= self._phase_until:
            self.robot.stop()
            self.mode = "IDLE"
            self._phase, self._phase_until = "REST", now + self._rng.uniform(30, 90)
            self.look(yaw=self._rng.choice((-35, 35)))  # pause and look around, like a pet
            return "rest"
        if self._unsafe(requested=False):
            self.robot.stop()
            self.mode = "IDLE"
            return "not allowed"
        front = self.sensors.clearance("front") if self.sensors else None
        if front is None:
            self.robot.stop()
            self.mode = "IDLE"
            return "no data"
        self.mode = "PATROL"
        ranges = self.sensors.ranges() if hasattr(self.sensors, "ranges") else {}
        left, right = ranges.get("Left"), ranges.get("Right")
        roomier_left = (left or 0) >= (right or 0)
        if front == 0.0 or front < MIN_ROAM_M:
            done = self.escape(requested=False)
            self.mode = "PATROL"
            if done == "stuck":
                self._phase, self._phase_until = "REST", now + 30
                self.mode = "IDLE"
                return "boxed in"
            return "turned away"
        if front < CRUISE_M:
            self._drive(0.5, 0.9 if roomier_left else -0.9)  # curve towards the open side
            return "steer"
        self._drift = max(-0.4, min(0.4, self._drift + self._rng.uniform(-0.15, 0.15)))
        self._drive(1.0, self._drift)  # cruise in a gentle, wandering curve
        return "cruise"

    # ------------------------------------------------------------------
    # Drive pad (dashboard), like the one on Aisty's own web page
    # ------------------------------------------------------------------

    MANUAL_CLEARANCE_M = 0.35

    def manual_drive(self, linear, angular):
        """One press of the drive pad (re-sent while held; Aisty stops by itself after 1.5 s).

        linear/angular are directions -1..1 (both = a curve) times the speed setting.
        The same sensor checks apply as for everything else; (0, 0) stops."""
        linear, angular = max(-1.0, min(1.0, float(linear))), max(-1.0, min(1.0, float(angular)))
        if self.mode not in ("IDLE", "PATROL", "MANUAL"):
            self.cancel()
        self.pause_patrol()
        if linear == 0 and angular == 0:
            self.robot.stop()
            self.mode = "IDLE"
            return {"success": True, "stopped": True}
        reason = self._unsafe(requested=True)
        if reason:
            self.robot.stop()
            return {"success": False, "reason": reason}
        direction = "back" if linear < 0 else "front"
        need = self.MANUAL_CLEARANCE_M if linear != 0 else TURN_CLEARANCE_M
        ok, distance = self._clear(direction, need)
        if not ok:
            self.robot.stop()
            if distance is None:
                return {"success": False, "reason": f"no {direction} distance reading"}
            if distance == 0.0:
                return {"success": False, "reason": f"drop-off {direction}"}
            return {"success": False, "reason": f"obstacle {distance:.2f} m {direction}"}
        self.mode, self._manual_at = "MANUAL", self._mono()
        return {"success": self._drive(linear, angular) is True, "clearance_m": distance}

    def _expire_manual(self):
        """The drive pad stops sending when released (or the page closes): back to idle."""
        if self.mode == "MANUAL" and self._mono() - self._manual_at > 3:
            self.mode = "IDLE"

    # ------------------------------------------------------------------
    # Touch and bump (always-on sensors, 2026-12-08)
    # ------------------------------------------------------------------

    TOUCH_WORDS = {
        "chin": ("Hee hee, that tickles!", "HAPPY"),
        "scruff": ("Hey, that's my neck!", "SURPRISED"),
    }

    def on_touch(self, position):
        """Head pat or chin scratch: Aisty leans into it like a pet."""
        if not self.enabled:
            return None
        now = self._mono()
        if now - self._last_touch < 1.5:
            return None  # one reaction per pat
        self._last_touch = now
        self.pause_patrol()
        key = str(position).lower()
        words, face = next(((w, f) for part, (w, f) in self.TOUCH_WORDS.items() if part in key),
                           ("That feels nice!", "LOVE"))
        try:
            self.robot.set_expression(face)
            roll = 15 if "left" in key else -15 if "right" in key else 0
            self.robot.move_head(-10, roll, self.head_yaw)  # lean into the hand
        except Exception as exc:
            handle_error("PetBehaviour.Touch", exc)
        if now - self._last_touch_words > 20:
            self._last_touch_words = now
            self.say(words)
        elif self.play_sound is not None:
            self.play_sound("s_Love.wav")
        self._note(f"touched: {position}")
        return words

    def on_bump(self, sensor):
        """A bumper was pressed: stop at once, then ease away from it."""
        self.cancel()  # ends following, approaching, roaming...
        self._phase_until = self._mono() + 10  # ...but patrol carries on soon, away from the bump
        try:
            self.robot.stop()
        except Exception:
            pass
        now = self._mono()
        front = "front" in str(sensor).lower()
        self._note(f"bumped: {sensor}")
        if now - self._last_bump_words > 10:
            self._last_bump_words = now
            self.say("Oops! Sorry.")
        elif self.play_sound is not None:
            self.play_sound("s_PhraseOwOwOw.wav")
        threading.Thread(target=self._ease_off, args=(front,), daemon=True).start()
        return "front" if front else "back"

    def _ease_off(self, front):
        """Get away from what was bumped: whichever way is free (not just straight back)."""
        with self._drive_lock:
            if self._unsafe(requested=True):
                return False
            return self.escape(blocked="front" if front else "back", requested=True) != "stuck"

    def free_directions(self, blocked=None):
        """How much room Aisty has each way (metres; None = no reading).

        front/back from the range + edge sensors; left/right from the angled
        front-corner sensors, which see where a turn would point Aisty."""
        ranges = self.sensors.ranges() if self.sensors is not None and hasattr(self.sensors, "ranges") else {}
        room = {"front": self.sensors.clearance("front") if self.sensors else None,
                "back": self.sensors.clearance("back") if self.sensors else None,
                "left": ranges.get("Left"), "right": ranges.get("Right")}
        if blocked in room:
            room[blocked] = 0.0  # a bumper says so, whatever the distance sensor thinks
        return room

    def escape(self, blocked=None, requested=False):
        """Close to something: move the way that is free instead of stopping everything.

        Owner 2026-12-09: "if the back is blocked, choose front, left or right, not stop
        the whole thing". Order: drive on if the front is open; turn towards the open
        side; reverse a little if the back is open, then turn; only if nothing is free
        does Aisty stay put ("stuck")."""
        room = self.free_directions(blocked)
        front, back = room["front"], room["back"]
        left, right = room["left"], room["right"]
        side = 1.0 if (left or 0) >= (right or 0) else -1.0
        best_side = max(left or 0, right or 0)
        self._note("escape: room " + ", ".join(f"{k} {'?' if v is None else f'{v:.2f}'}" for k, v in room.items()))
        if front is not None and front >= MIN_ROAM_M:
            self._drive(1.0, 0.0)
            self._sleep(0.5)
            self.robot.stop()
            return "forward"
        if front is not None and front != 0.0 and best_side >= 0.3:
            if self.turn_by(self._rng.uniform(70, 110) * side, timeout=4, requested=requested):
                return "turned left" if side > 0 else "turned right"
        if back is not None and back >= BACK_UP_CLEARANCE_M:
            self._drive(-1.0, 0.0)
            self._sleep(0.6)
            self.robot.stop()
            if self.turn_by(self._rng.uniform(100, 160) * side, timeout=5, requested=requested):
                return "reversed and turned"
            return "reversed"
        for direction in (side, -side):  # last try: turn whichever way works
            if self.turn_by(self._rng.uniform(90, 150) * direction, timeout=4, requested=requested):
                return "turned"
        self.robot.stop()
        self._note("escape: no free direction, waiting")
        return "stuck"

    SPOKEN = {
        "approach": "Coming!",
        "follow": "Okay, I'll follow you. Say stop when you want me to stay.",
        "face_person": "I'm looking at you.",
        "handshake": None,  # the handshake speaks for itself
        "find_person": "Okay, let me look for someone.",
    }

    # Behaviours DeepSeek may choose by itself in a reply (following is only on request).
    PROMPT_ACTIONS = (
        ("face_person", "turn your whole body to face the person"),
        ("approach", "roll over to the person, stopping at a safe distance"),
        ("handshake", "hold out your hand for a handshake, e.g. when meeting someone"),
        ("find_person", "look around for a person and go over to them"),
    )

    def prompt_actions(self):
        if not self.enabled:
            return []
        if self.motion is not None and not self.motion.enabled:
            return [a for a in self.PROMPT_ACTIONS if a[0] == "handshake"]
        return list(self.PROMPT_ACTIONS)

    def check(self, behaviour, requested=True):
        """Why this behaviour cannot run now, or None (requested = the user asked for it)."""
        self._expire_manual()
        if behaviour not in self.SPOKEN:
            return "I don't know that one"
        if not self.enabled:
            return "my pet behaviour is switched off"
        if self.mode not in ("IDLE", "PATROL") and behaviour != "face_person":
            return "I'm already busy moving"
        if behaviour in ("approach", "follow", "find_person"):
            reason = self._unsafe(requested)
            if reason:
                return reason
            if self.sensors is None or self.sensors.clearance("front") is None:
                return "I can't read my distance sensors right now"
        return None

    def run(self, behaviour, requested=True):
        """Run one behaviour to the end (call it on a background thread)."""
        self.pause_patrol()
        self._cancel.clear()
        try:
            if behaviour == "approach":
                result = self.approach(requested=requested)
            elif behaviour == "follow":
                result = self.follow()
            elif behaviour == "handshake":
                result = self.handshake(requested)
            elif behaviour == "find_person":
                result = self.find_person(requested)
            elif behaviour == "face_person":
                result = {"success": self.face_person(requested)}
            else:
                result = {"success": False, "reason": "unknown behaviour"}
        except Exception as exc:
            handle_error("PetBehaviour", exc)
            try:
                self.robot.stop()
            except Exception:
                pass
            self.mode = "IDLE"
            result = {"success": False, "reason": "error"}
        self._note(f"{behaviour}: {result.get('reason', 'done') if isinstance(result, dict) else result}")
        return result

    def start(self, detect_faces=True, detect_objects=True, rearm=None):
        """Start the sensor feed and Aisty's on-board detectors.

        The detectors are switched on again every time the feed (re)connects,
        so they stay on even after Aisty restarts (owner: all sensors always on).
        ``rearm`` = extra things to switch back on (e.g. face recognition)."""
        if hasattr(self.sensors, "on_touch"):
            self.sensors.on_touch = self.on_touch
            self.sensors.on_bump = self.on_bump

        def arm():
            calls = []
            if detect_faces:
                calls.append(("set_face_detection", (True,)))
            if detect_objects:
                calls.append(("set_object_detection", (True,)))
            for name, args in calls:
                method = getattr(self.robot, name, None)
                if callable(method):
                    try:
                        self.detectors[name] = bool(method(*args))
                    except Exception as exc:
                        self.detectors[name] = False
                        handle_error("PetBehaviour", exc)
            if callable(rearm):
                try:
                    rearm()
                except Exception as exc:
                    handle_error("PetBehaviour", exc)

        self.detectors = {}
        if hasattr(self.sensors, "on_connect"):
            self.sensors.on_connect = arm  # runs on connect and on every reconnect
        else:
            arm()
        starter = getattr(self.sensors, "start", None)
        if callable(starter):
            starter()
        return {"success": True}

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.cancel()
        return {"success": True, "enabled": self.enabled}

    def get_status(self):
        health = getattr(self.sensors, "health", None)
        return {"module": "PetBehaviour", "enabled": self.enabled, "mode": self.mode,
                "sensors": health() if callable(health) else {"connected": True, "live": ["simulation"]},
                "patrol_phase": self._phase, "patrol_running": bool(self._patrol_thread and self._patrol_thread.is_alive()),
                "patrol_waiting_for": self._patrol_waiting(),
                "sensor_feed": bool(getattr(self.sensors, "connected", False)), "recent": self.log[-8:],
                "detectors": dict(getattr(self, "detectors", {}))}


class SimulatedSensors:
    """Stand-in feed for simulation mode and tests."""

    def __init__(self):
        self.yaw = 0.0
        self.connected = True
        self.face = None
        self.speech = None
        self.front = 2.0
        self.back = 2.0
        self.left = None
        self.right = None

    def recent_face(self, max_age=1.5):
        return self.face

    def recent_speech(self, max_age=8, min_strength=25):
        return self.speech

    objects = None  # {label: {"confidence", "bearing", ...}} set by tests

    def recent_objects(self, max_age=30):
        return dict(self.objects or {})

    def recent_person(self, max_age=2.0):
        return (self.objects or {}).get("person")

    def clearance(self, direction, max_age=1.0):
        return self.front if direction == "front" else self.back

    def ranges(self, max_age=1.0):
        front = self.front if self.front else None
        return {"Center": front, "Left": self.left if self.left is not None else front,
                "Right": self.right if self.right is not None else front, "Back": self.back}
