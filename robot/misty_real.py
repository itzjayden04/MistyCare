# ==========================================
# MISTYCARE - REAL MISTY 2 ROBOT ADAPTER
# Roadmap 8.1 - 8.8 (Phase 12)
# ==========================================

"""Drive a real Misty 2 through its local REST API.

Implements the same RobotInterface as MistySimulation, so every MistyCare
service works unchanged (8.8). Safety rules (12.5):

- Movement speed is capped (MISTY_MAX_SPEED_PERCENT, default 20 %).
- Every drive command is time-limited on the robot itself (/api/drive/time),
  so Misty stops even if MistyCare crashes before sending stop.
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
from robot.robot_interface import RobotInterface

logger = setup_logger("MistyCare.MistyReal")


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

    def record_audio(self, seconds, sleep=time.sleep, on_started=None):
        """Record from Misty's microphone and return the WAV bytes, or None.

        The recording is deleted from the robot straight after it is fetched.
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
                # put MistyCare's colour back so purple/blue mean what we say.
                try:
                    on_started()
                except Exception:
                    pass
            try:
                sleep(seconds)
            finally:
                stopped = self._ok("POST", "/api/audio/record/stop")
            if not stopped:
                return None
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

    TOF_POSITIONS = {"front": {"Center", "Left", "Right"}, "back": {"Back"}}

    def get_clearance(self, direction, timeout=2.0, connect=None):
        """Shortest valid time-of-flight distance (metres) in that direction, or None."""
        positions = self.TOF_POSITIONS.get(direction)
        if not self.connected or positions is None:
            return None
        import json as _json
        if connect is None:
            from websockets.sync.client import connect
        readings, deadline = {}, time.monotonic() + timeout
        try:
            with connect(self.pubsub_url, open_timeout=3) as socket:
                socket.send(_json.dumps({"Operation": "subscribe", "Type": "TimeOfFlight",
                                         "DebounceMs": 100, "EventName": "MistyCareClearance"}))
                while time.monotonic() < deadline and set(readings) != positions:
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
                    position = message.get("sensorPosition")
                    distance = message.get("distanceInMeters")
                    if position in positions and message.get("status", 0) == 0 \
                            and isinstance(distance, (int, float)) and distance > 0:
                        readings[position] = float(distance)
                socket.send(_json.dumps({"Operation": "unsubscribe", "EventName": "MistyCareClearance"}))
        except Exception:
            self.last_error = "ClearanceUnavailable"
            return None
        return min(readings.values()) if readings else None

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
    # State monitoring (8.7)
    # ------------------------------------------------------------------

    def get_battery(self):
        battery = self._request("GET", "/api/battery") if self.connected else None
        if not isinstance(battery, dict):
            return None
        percent = battery.get("chargePercent")
        return {
            "charge_percent": round(percent * 100) if isinstance(percent, (int, float)) else None,
            "is_charging": battery.get("isCharging"),
            "state": battery.get("state"),
            "health_percent": round(battery["healthPercent"] * 100)
            if isinstance(battery.get("healthPercent"), (int, float)) else None,
        }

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
