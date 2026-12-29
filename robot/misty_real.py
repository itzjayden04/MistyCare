# ==========================================
# AISTYCARE - REAL MISTY 2 ROBOT ADAPTER
# Roadmap 8.1 - 8.8 (Phase 12)
# ==========================================

"""Drive a real Misty 2 through its local REST API.

Implements the same RobotInterface as MistySimulation, so every AIstyCARE
service works unchanged (8.8). Safety rules (12.5):

- Movement speed is capped (MISTY_MAX_SPEED_PERCENT, default 20 %).
- Every drive command is time-limited on the robot itself (/api/drive/time),
  so Misty stops even if AIstyCARE crashes before sending stop.
- stop() and disconnect() always send /api/drive/stop.
- Status never exposes Wi-Fi keys, network IDs or serial numbers.
"""

import base64
import math
import threading
import time

import requests

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger
from robot.builtins import ACTIONS, IMAGES, SOUNDS, script_is_safe
from robot.robot_interface import RobotInterface

logger = setup_logger("AIstyCARE.MistyReal")


class MistyRealRobot(RobotInterface):

    EXPRESSION_IMAGES = {
        "NEUTRAL": "e_DefaultContent.jpg",
        "HAPPY": "e_Joy.jpg",
        "LOVE": "e_Love.jpg",
        "SLEEPY": "e_Sleepy.jpg",
        "CURIOUS": "e_ContentLeft.jpg",
        "PANIC": "e_Terror.jpg",
        "WORRIED": "e_ApprehensionConcerned.jpg",
        "SAD": "e_Sadness.jpg",
        "SURPRISED": "e_Surprise.jpg",
    }
    TRANSITIONS = {"BREATHE": "Breathe", "BLINK": "Blink"}
    DRIVE_TIME_LIMIT_MS = 1500
    TIMEOUT_SECONDS = 5
    RECORDING_NAME = "mistycare_listen.wav"
    MAX_RECORD_SECONDS = 15

    def __init__(self, ip, port=80, max_speed_percent=20, session=None):
        if not isinstance(ip, str) or not ip.strip():
            raise ValueError("Misty IP address is required.")
        if not isinstance(max_speed_percent, (int, float)) or not 1 <= max_speed_percent <= 100:
            raise ValueError("max_speed_percent must be from 1 to 100.")
        self.base_url = f"http://{ip.strip()}:{int(port)}"
        self.max_speed_percent = float(max_speed_percent)
        self.session = session or requests.Session()
        self._lock = threading.Lock()
        self.connected = False
        self.moving = False
        self.current_speech = None
        self.expression = None
        self.led_color = {"red": 0, "green": 0, "blue": 0}
        self.voice = {"speech_rate": 1.0, "pitch": 1.0, "volume": 80}
        self.device = {}
        self.last_error = None
        self._mic_lock = threading.Lock()  # Misty records one thing at a time
        self._recordings = 0
        self._scripts, self._scripts_retry_at = None, 0.0

    # ------------------------------------------------------------------
    # HTTP helpers (8.2)
    # ------------------------------------------------------------------

    def _request(self, method, path, payload=None):
        """Return the API "result" value, or None on any failure (logged, not raised)."""
        try:
            response = self.session.request(method, self.base_url + path, json=payload,
                                            timeout=self.TIMEOUT_SECONDS)
            response.raise_for_status()
            body = response.json()
            if isinstance(body, dict) and str(body.get("status", "Success")).lower() not in ("success", ""):
                raise RuntimeError("Misty API reported a failure.")
            self.last_error = None
            return body.get("result") if isinstance(body, dict) else body
        except Exception as exc:
            self.last_error = type(exc).__name__
            # Path only (no bodies): enough to see which robot call failed.
            logger.warning("Misty API call failed: %s %s (%s)", method, path.split("?")[0], type(exc).__name__)
            handle_error("MistyReal", RuntimeError(f"Misty API call failed: {method} {path}"))
            return None

    def _ok(self, method, path, payload=None):
        result = self._request(method, path, payload)
        return result is True or (result is not None and result is not False)

    # ------------------------------------------------------------------
    # Connection (8.1)
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        device = self._request("GET", "/api/device")
        if not isinstance(device, dict):
            self.connected = False
            return False
        self.device = {
            "robot_version": device.get("robotVersion"),
            "sensory_service_version": device.get("sensoryServiceAppVersion"),
            "ip_address": device.get("ipAddress"),
        }
        self.connected = True
        self._scripts, self._scripts_retry_at = None, 0.0  # read again: actions can be edited on the robot
        logger.info("Connected to Misty 2. Robot version: %s", self.device.get("robot_version"))
        return True

    def disconnect(self) -> bool:
        if self.connected:
            self.stop()
        self.connected = False
        return True

    def reconnect(self) -> bool:
        self.connected = False
        return self.connect()

    # ------------------------------------------------------------------
    # Movement (8.3)
    # ------------------------------------------------------------------

    def move(self, linear_velocity: float, angular_velocity: float) -> bool:
        if not self.connected:
            return False
        for value in (linear_velocity, angular_velocity):
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not math.isfinite(value) or not -1.0 <= value <= 1.0):
                logger.warning("Rejected unsafe movement command.")
                return False
        payload = {
            "LinearVelocity": round(linear_velocity * self.max_speed_percent, 1),
            "AngularVelocity": round(angular_velocity * self.max_speed_percent, 1),
            "TimeMs": self.DRIVE_TIME_LIMIT_MS,
        }
        ok = self._ok("POST", "/api/drive/time", payload)
        self.moving = ok and (linear_velocity != 0 or angular_velocity != 0)
        return ok

    def stop(self) -> bool:
        ok = self._ok("POST", "/api/drive/stop")
        if ok:
            self.moving = False
        return ok

    # ------------------------------------------------------------------
    # Speech (8.4)
    # ------------------------------------------------------------------

    def speak(self, text: str) -> bool:
        if not self.connected or not isinstance(text, str) or not text.strip():
            return False
        payload = {"Text": text.strip(), "Flush": True,
                   "Pitch": self.voice["pitch"], "SpeechRate": self.voice["speech_rate"]}
        ok = self._ok("POST", "/api/tts/speak", payload)
        self.current_speech = "OUTPUT_REQUESTED" if ok else self.current_speech
        return ok

    def stop_speaking(self) -> bool:
        if not self.connected:
            return False
        ok = self._ok("POST", "/api/tts/stop")
        if ok:
            self.current_speech = "STOPPED"
        return ok

    def set_voice(self, speech_rate: float, pitch: float, volume: int) -> bool:
        if not self.connected:
            return False
        if not self._ok("POST", "/api/audio/volume", {"Volume": int(volume)}):
            return False
        self.voice = {"speech_rate": float(speech_rate), "pitch": float(pitch), "volume": int(volume)}
        return True

    # ------------------------------------------------------------------
    # Microphone (8.6)
    # ------------------------------------------------------------------

    def record_audio(self, seconds, sleep=time.sleep, on_started=None, on_stopped=None, fetch_later=False):
        """Record from Misty's microphone and return the WAV bytes, or None.

        The recording is deleted from the robot straight after it is fetched.
        ``on_stopped`` runs as soon as recording stops (Misty switches its own
        recording light off then). With ``fetch_later`` the microphone is free
        again at once and a function that downloads the clip is returned, so the
        next clip can start while this one is still travelling over Wi-Fi
        (owner 2026-12-09: keep listening, keep the light on).
        """
        if not self.connected or not isinstance(seconds, (int, float)) \
                or not 1 <= seconds <= self.MAX_RECORD_SECONDS:
            return None
        with self._mic_lock:
            self._recordings += 1
            name = f"mistycare_listen_{self._recordings % 4}.wav"  # never reuse a file still being read
            if not self._ok("POST", "/api/audio/record/start", {"FileName": name}):
                # A recording may be stuck from an earlier failure: stop it so the next try works.
                self._request("POST", "/api/audio/record/stop")
                return None
            if on_started is not None:
                # Misty turns its own blue "recording" light on when recording starts;
                # put AIstyCARE's colour back so purple/blue mean what we say.
                try:
                    on_started()
                except Exception:
                    pass
            try:
                sleep(seconds)
            finally:
                stopped = self._ok("POST", "/api/audio/record/stop")
                if on_stopped is not None:
                    try:
                        on_stopped()
                    except Exception:
                        pass
            if not stopped:
                return None
            if fetch_later:
                return lambda: self._fetch_clip(name, sleep)
        return self._fetch_clip(name, sleep)

    def _fetch_clip(self, name, sleep=time.sleep):
        sleep(0.5)  # give Misty a moment to finish writing the file
        try:
            result = self._request("GET", f"/api/audio?FileName={name}&Base64=true")
            encoded = result.get("base64") if isinstance(result, dict) else None
            return base64.b64decode(encoded) if encoded else None
        except ValueError:
            self.last_error = "InvalidAudio"
            return None
        finally:
            self._request("DELETE", f"/api/audio?FileName={name}")

    # ------------------------------------------------------------------
    # LED and expressions (8.5)
    # ------------------------------------------------------------------

    def set_led(self, red: int, green: int, blue: int) -> bool:
        if not self.connected:
            return False
        values = (red, green, blue)
        if any(not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 255 for v in values):
            return False
        ok = self._ok("POST", "/api/led", {"red": red, "green": green, "blue": blue})
        if ok:
            self.led_color = {"red": red, "green": green, "blue": blue}
        return ok

    def set_led_pattern(self, rgb, rgb2, pattern: str, period_ms: int) -> bool:
        if not self.connected or pattern not in self.TRANSITIONS:
            return False
        values = list(rgb) + list(rgb2)
        if any(not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 255 for v in values):
            return False
        ok = self._ok("POST", "/api/led/transition", {
            "Red": rgb[0], "Green": rgb[1], "Blue": rgb[2],
            "Red2": rgb2[0], "Green2": rgb2[1], "Blue2": rgb2[2],
            "TransitionType": self.TRANSITIONS[pattern], "TimeMs": max(100, int(period_ms))})
        if ok:
            self.led_color = {"red": rgb[0], "green": rgb[1], "blue": rgb[2]}
        return ok

    # ------------------------------------------------------------------
    # Faces (Misty's built-in face training and recognition)
    # ------------------------------------------------------------------

    def known_faces(self):
        result = self._request("GET", "/api/faces") if self.connected else None
        return [str(name) for name in result] if isinstance(result, list) else None

    def start_face_training(self, name):
        return self.connected and self._ok("POST", "/api/faces/training/start", {"FaceId": name})

    def cancel_face_training(self):
        return self.connected and self._ok("POST", "/api/faces/training/cancel")

    def forget_face(self, name):
        from urllib.parse import quote
        return self.connected and self._ok("DELETE", f"/api/faces?FaceId={quote(name)}")

    def set_face_recognition(self, enabled):
        path = "/api/faces/recognition/start" if enabled else "/api/faces/recognition/stop"
        return self.connected and self._ok("POST", path)

    def take_picture(self, width=640, height=480):
        """One JPEG from Misty's RGB camera, as bytes (kept in memory only; never saved by AIstyCARE)."""
        if not self.connected:
            return None
        import base64 as _b64
        result = self._request("GET", f"/api/cameras/rgb?Base64=true&Width={int(width)}&Height={int(height)}"
                                      "&FileName=mistycare_vision&DisplayOnScreen=false&OverwriteExisting=true")
        data = result.get("base64") if isinstance(result, dict) else None
        if not isinstance(data, str) or not data:
            return None
        try:
            return _b64.b64decode(data)
        except (ValueError, TypeError):
            return None

    def set_object_detection(self, enabled, min_confidence=0.55):
        """Misty's own on-board object detector (80 everyday things: person, chair, cup, ...).

        It runs on the robot in real time; results arrive on the WebSocket as
        ObjectDetection events, so no pictures have to travel over Wi-Fi."""
        if not enabled:
            return self.connected and self._ok("POST", "/api/objects/detection/stop")
        return self.connected and self._ok("POST", "/api/objects/detection/start",
                                           {"MinimumConfidence": float(min_confidence), "ModelId": 0,
                                            "MaxTrackHistory": 3})

    def set_face_detection(self, enabled):
        """Where faces are (bearing/elevation) without identifying anyone."""
        path = "/api/faces/detection/start" if enabled else "/api/faces/detection/stop"
        return self.connected and self._ok("POST", path)

    # Range sensors look ahead/behind; edge sensors look down for drop-offs.
    TOF_RANGE = {"front": {"Center", "Left", "Right"}, "back": {"Back"}}
    TOF_EDGE = {"front": {"DownFrontLeft", "DownFrontRight"}, "back": {"DownBackLeft", "DownBackRight"}}
    NO_TARGET_M = 1.0   # range sensors report a non-zero status when nothing is in range
    WEAK_COUNTS_BELOW_M = 0.12  # a weak (non-zero status) reading only counts when this close

    @classmethod
    def range_distance(cls, readings):
        """Nearest obstacle from (distance, status) range readings.

        Status 0 = a real target: trusted. A non-zero status (102 "signal too weak",
        104 "out of range") means no reliable target. Owner test 2026-12-09: in open
        space the front sensors gave status-102 readings jumping between 0.05 and
        0.4 m, so Misty thought a wall was in front of it and never moved. Weak
        readings now only count when very close. Misty's own hazard system and
        bumpers still stop the wheels on contact.
        """
        valid = [d for d, status in readings if status == 0 and d > 0]
        weak = [d for d, status in readings if status != 0 and 0 < d < cls.WEAK_COUNTS_BELOW_M]
        distances = valid + weak
        return min(distances) if distances else cls.NO_TARGET_M
    DROP_OFF_M = 0.06   # floor further away than this under an edge sensor = drop-off

    def get_clearance(self, direction, timeout=4.0, connect=None):
        """Free distance (metres) in that direction from Misty's time-of-flight sensors.

        Returns None when the sensors did not report (unknown = not safe),
        0.0 when an edge sensor sees a drop-off, otherwise the nearest distance
        a range sensor reports (see ``range_distance`` for weak readings).
        """
        ranges, edges = self.TOF_RANGE.get(direction), self.TOF_EDGE.get(direction)
        if not self.connected or ranges is None:
            return None
        import json as _json
        if connect is None:
            from websockets.sync.client import connect
        readings, deadline = {}, time.monotonic() + timeout
        wanted = ranges | edges
        try:
            with connect(self.pubsub_url, open_timeout=3) as socket:
                socket.send(_json.dumps({"Operation": "subscribe", "Type": "TimeOfFlight",
                                         "DebounceMs": 100, "EventName": "MistyCareClearance"}))
                while time.monotonic() < deadline and not wanted <= set(readings):
                    try:
                        raw = socket.recv(timeout=max(0.1, deadline - time.monotonic()))
                    except TimeoutError:
                        break
                    try:
                        message = _json.loads(raw).get("message")
                    except (ValueError, AttributeError):
                        continue
                    if not isinstance(message, dict):
                        continue
                    position, distance = message.get("sensorPosition"), message.get("distanceInMeters")
                    if position in wanted and isinstance(distance, (int, float)):
                        readings[position] = (float(distance), message.get("status", 0))
                try:
                    socket.send(_json.dumps({"Operation": "unsubscribe", "EventName": "MistyCareClearance"}))
                except Exception:
                    pass
        except Exception:
            self.last_error = "ClearanceUnavailable"
            return None
        range_readings = [readings[p] for p in ranges if p in readings]
        edge_readings = [readings[p] for p in edges if p in readings]
        if not range_readings or not edge_readings:
            return None  # a sensor group did not report: unknown, so not safe
        if any(status == 0 and distance > self.DROP_OFF_M for distance, status in edge_readings):
            return 0.0  # drop-off (table edge, stairs)
        return self.range_distance(range_readings)

    @property
    def pubsub_url(self):
        return self.base_url.replace("http://", "ws://", 1) + "/pubsub"

    def move_head(self, pitch: float, roll: float, yaw: float) -> bool:
        if not self.connected:
            return False
        head = self.clamp_head(pitch, roll, yaw)
        return self._ok("POST", "/api/head", {"Pitch": head["pitch"], "Roll": head["roll"], "Yaw": head["yaw"],
                                             "Velocity": 60, "Units": "degrees"})

    def move_arms(self, left: float, right: float) -> bool:
        if not self.connected:
            return False
        return self._ok("POST", "/api/arms/set", {
            "LeftArmPosition": self.clamp_arm(left), "RightArmPosition": self.clamp_arm(right),
            "LeftArmVelocity": 60, "RightArmVelocity": 60, "Units": "degrees"})

    def set_expression(self, expression: str) -> bool:
        if not self.connected or not isinstance(expression, str):
            return False
        image = self.EXPRESSION_IMAGES.get(expression.strip().upper())
        if image is None:
            return False
        ok = self._ok("POST", "/api/images/display", {"FileName": image})
        if ok:
            self.expression = expression.strip().upper()
        return ok

    # ------------------------------------------------------------------
    # Misty's built-in actions, images and sounds
    # ------------------------------------------------------------------

    def _builtin_action_ok(self, name):
        """The action exists on this robot and its script only uses face, light, head, arms and sound."""
        if self._scripts is None:
            if time.monotonic() < self._scripts_retry_at:
                return False
            listed = self._request("GET", "/api/actions")
            if not isinstance(listed, list):
                self._scripts_retry_at = time.monotonic() + 60
                return False
            self._scripts = {a.get("name"): a.get("script") for a in listed if isinstance(a, dict)}
        if not script_is_safe(self._scripts.get(name)):
            logger.warning("Built-in action %s is missing or uses commands that are not allowed.", name)
            return False
        return True

    def play_action(self, name: str) -> bool:
        if not self.connected or name not in ACTIONS or not self._builtin_action_ok(name):
            return False
        ok = self._ok("POST", "/api/actions/start", {"name": name})
        if ok and ACTIONS[name][3]:
            self.expression = ACTIONS[name][3]
        return ok

    def show_image(self, name: str) -> bool:
        if not self.connected or name not in IMAGES:
            return False
        ok = self._ok("POST", "/api/images/display", {"FileName": name})
        if ok and IMAGES[name][2]:
            self.expression = IMAGES[name][2]
        return ok

    def play_sound(self, name: str) -> bool:
        return self.connected and name in SOUNDS and self._ok("POST", "/api/audio/play", {"FileName": name})

    # ------------------------------------------------------------------
    # State monitoring (8.7)
    # ------------------------------------------------------------------

    BATTERY_CACHE_S = 30  # the dashboard asks often; Misty's web server is easily overloaded

    def get_battery(self, max_age=None):
        max_age = self.BATTERY_CACHE_S if max_age is None else max_age
        cached = getattr(self, "_battery", None)
        if cached and time.monotonic() - cached[0] <= max_age:
            return cached[1]
        battery = self._request("GET", "/api/battery") if self.connected else None
        if not isinstance(battery, dict):
            return cached[1] if cached and time.monotonic() - cached[0] <= 600 else None
        percent = battery.get("chargePercent")
        result = {
            "charge_percent": round(percent * 100) if isinstance(percent, (int, float)) else None,
            "is_charging": battery.get("isCharging"),
            "state": battery.get("state"),
            "health_percent": round(battery["healthPercent"] * 100)
            if isinstance(battery.get("healthPercent"), (int, float)) else None,
        }
        self._battery = (time.monotonic(), result)
        return result

    def get_status(self) -> dict:
        return {
            "robot": "Misty 2",
            "mode": "REAL",
            "connected": self.connected,
            "moving": self.moving,
            "led_color": dict(self.led_color),
            "expression": self.expression,
            "current_speech": self.current_speech,
            "voice": dict(self.voice),
            "battery": self.get_battery(),
            "robot_version": self.device.get("robot_version"),
            "max_speed_percent": self.max_speed_percent,
            "last_error": self.last_error,
        }
