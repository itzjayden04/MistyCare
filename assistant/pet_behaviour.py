# ==========================================
# MISTYCARE - PET-LIKE AUTONOMOUS BEHAVIOUR
# Owner request 2026-12-08
# ==========================================

"""Misty behaves like a pet instead of a command-only robot.

Behaviours (all safety-gated, all optional):
- turn_to_voice: when someone says "Hello Misty", Misty turns its head, and
  its body if needed, towards where the voice came from.
- look_at_person: while awake, Misty keeps its head pointed at the face it sees.
- approach: "come here" - turn towards the person and roll closer in short
  steps, stopping about 0.75 m away or at any obstacle.
- follow: "follow me" - keep facing the person and keep about 0.75 m away until
  told to stop or the person is lost for 20 s.
- handshake: "shake my hand" - face the person and hold out the right arm.
- idle life: while awake and idle, small random glances and head tilts, and a
  look towards new voices.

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

logger = setup_logger("MistyCare.Pet")

TURN_CLEARANCE_M = 0.25
FOLLOW_DISTANCE_M = 0.75  # open space reads 0.8-0.9 m on the real robot
FOLLOW_TIMEOUT_S = 20
HEAD_YAW_LIMIT = 60
HEAD_ONLY_DEG = 25   # voices closer to straight ahead than this: just turn the head
# Misty reports where voices come from as 0-360 degrees (peak of its polar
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
        self.mode = "IDLE"           # IDLE, APPROACH, FOLLOW, HANDSHAKE, TURNING
        self.head_yaw = 0.0
        self.head_pitch = -5.0
        self.enabled = True
        self._next_idle = 0.0
        self.log = []

    # ------------------------------------------------------------------
    # Safety helpers
    # ------------------------------------------------------------------

    def _unsafe(self):
        alert = getattr(self.motion, "alert_provider", None) if self.motion else None
        for provider in (self.safety_provider, alert):
            try:
                if provider and provider():
                    return "a safety alert is active"
            except Exception:
                return "unknown"
        if self.motion is not None and not self.motion.enabled:
            return "autonomous movement is switched off"
        charging = getattr(self.motion, "charging_provider", None) if self.motion else None
        try:
            if charging and charging():
                return "Misty is on its charger"
        except Exception:
            return "unknown"
        return None

    def _clear(self, direction, need):
        value = self.sensors.clearance(direction) if self.sensors else None
        return value is not None and value >= need, value

    def cancel(self):
        """Stop approach/follow/turning immediately."""
        self._cancel.set()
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

    def turn_by(self, degrees, timeout=6.0):
        """Turn in place by roughly ``degrees`` (+ = left). Returns True if done."""
        degrees = max(-180.0, min(180.0, float(degrees)))
        if abs(degrees) < 8:
            return True
        reason = self._unsafe()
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
                self.robot.move(0.0, 0.8 * direction)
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
        if self.turn_by(angle):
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
        """One tracking step: keep the head on the face Misty sees."""
        face = self.sensors.recent_face() if self.sensors else None
        if face is None:
            return False
        bearing = face["bearing"] * self.face_sign
        if abs(bearing) < 3 and abs(face["elevation"]) < 3:
            return True  # already centred; don't send a head command
        self.head_yaw = max(-HEAD_YAW_LIMIT, min(HEAD_YAW_LIMIT, self.head_yaw + 0.6 * bearing))
        # Misty's head pitch is negative when looking up; elevation is positive above centre.
        self.head_pitch = max(-25, min(20, self.head_pitch - 0.5 * face["elevation"]))
        self.robot.move_head(self.head_pitch, 0, self.head_yaw)
        return True

    def face_person(self):
        """Turn the body so the person is straight ahead (head back to centre)."""
        face = self.sensors.recent_face() if self.sensors else None
        if face is not None:
            target = self.head_yaw + face["bearing"] * self.face_sign
        else:
            target = self.voice_angle()
            if target is None:
                target = self.head_yaw
        if abs(target) > 15:
            self.turn_by(target)
        self.look(yaw=0)
        return True

    def approach(self, max_steps=6):
        """'Come here': face the person, then roll closer in short checked steps."""
        reason = self._unsafe()
        if reason:
            return {"success": False, "reason": reason}
        self._cancel.clear()
        self.mode = "APPROACH"
        try:
            self.face_person()
            steps = 0
            while steps < max_steps and not self._cancel.is_set():
                if self._unsafe():
                    break
                _, distance = self._clear("front", FOLLOW_DISTANCE_M)
                if distance is None or distance == 0.0:
                    reason = "no distance reading" if distance is None else "drop-off ahead"
                    return {"success": steps > 0, "reason": reason, "steps": steps}
                if distance <= FOLLOW_DISTANCE_M:
                    return {"success": True, "reason": "arrived", "steps": steps}
                self.robot.move(0.7, 0.0)
                self._sleep(0.8)
                self.robot.stop()
                steps += 1
                self.look_at_person()
            return {"success": steps > 0, "reason": "step limit", "steps": steps}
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
                face = self.sensors.recent_face() if self.sensors else None
                if face is None:
                    if self._mono() - last_seen > FOLLOW_TIMEOUT_S:
                        self.say("I lost you. I'll wait here.")
                        return {"success": True, "reason": "lost"}
                    self._sleep(0.5)
                    continue
                last_seen = self._mono()
                angle = self.head_yaw + face["bearing"] * self.face_sign
                if abs(angle) > 20:
                    self.turn_by(angle, timeout=3)
                    self.look(yaw=0)
                    continue
                self.look_at_person()
                ok, distance = self._clear("front", FOLLOW_DISTANCE_M)
                if ok and distance > FOLLOW_DISTANCE_M:
                    self.robot.move(0.7, 0.0)
                    self._sleep(0.6)
                    self.robot.stop()
                else:
                    self._sleep(0.5)
            return {"success": True, "reason": "done"}
        finally:
            self.robot.stop()
            self.mode = "IDLE"

    def handshake(self):
        self.mode = "HANDSHAKE"
        try:
            self.face_person()
            self.robot.move_arms(90, 0)       # right arm held out
            self.say("Nice to meet you! Here's my hand.")
            self._sleep(3)
            self.robot.move_arms(90, 90)
            return {"success": True}
        finally:
            self.mode = "IDLE"

    def idle_tick(self, awake):
        """Small signs of life; called regularly by the assistant."""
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

    SPOKEN = {
        "approach": "Coming!",
        "follow": "Okay, I'll follow you. Say stop when you want me to stay.",
        "face_person": "I'm looking at you.",
        "handshake": None,  # the handshake speaks for itself
    }

    # Behaviours DeepSeek may choose by itself in a reply (following is only on request).
    PROMPT_ACTIONS = (
        ("face_person", "turn your whole body to face the person"),
        ("approach", "roll over to the person, stopping at a safe distance"),
        ("handshake", "hold out your hand for a handshake, e.g. when meeting someone"),
    )

    def prompt_actions(self):
        if not self.enabled:
            return []
        if self.motion is not None and not self.motion.enabled:
            return [a for a in self.PROMPT_ACTIONS if a[0] == "handshake"]
        return list(self.PROMPT_ACTIONS)

    def check(self, behaviour):
        """Why this behaviour cannot run now, or None."""
        if behaviour not in self.SPOKEN:
            return "I don't know that one"
        if not self.enabled:
            return "my pet behaviour is switched off"
        if self.mode not in ("IDLE",) and behaviour != "face_person":
            return "I'm already busy moving"
        if behaviour in ("approach", "follow"):
            reason = self._unsafe()
            if reason:
                return reason
            if self.sensors is None or self.sensors.clearance("front") is None:
                return "I can't read my distance sensors right now"
        return None

    def run(self, behaviour):
        """Run one behaviour to the end (call it on a background thread)."""
        self._cancel.clear()
        try:
            if behaviour == "approach":
                result = self.approach()
            elif behaviour == "follow":
                result = self.follow()
            elif behaviour == "handshake":
                result = self.handshake()
            elif behaviour == "face_person":
                result = {"success": self.face_person()}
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

    def start(self):
        """Start the sensor feed and Misty's face detection (no identity, just where faces are)."""
        starter = getattr(self.sensors, "start", None)
        if callable(starter):
            starter()
        detect = getattr(self.robot, "set_face_detection", None)
        if callable(detect):
            try:
                detect(True)
            except Exception as exc:
                handle_error("PetBehaviour", exc)
        return {"success": True}

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.cancel()
        return {"success": True, "enabled": self.enabled}

    def get_status(self):
        return {"module": "PetBehaviour", "enabled": self.enabled, "mode": self.mode,
                "sensor_feed": bool(getattr(self.sensors, "connected", False)), "recent": self.log[-8:]}


class SimulatedSensors:
    """Stand-in feed for simulation mode and tests."""

    def __init__(self):
        self.yaw = 0.0
        self.connected = True
        self.face = None
        self.speech = None
        self.front = 2.0
        self.back = 2.0

    def recent_face(self, max_age=1.5):
        return self.face

    def recent_speech(self, max_age=8, min_strength=25):
        return self.speech

    def clearance(self, direction, max_age=1.0):
        return self.front if direction == "front" else self.back
