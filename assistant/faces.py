"""Face training and recognition using Aisty's built-in camera features.

How faces are learned (owner question, 2026-12-07): you do not upload a
photo. The person stands about 1 metre in front of Aisty, facing it, with
good light. AIstyCARE asks Aisty to train ("Look at me for a few seconds"),
Aisty's own LED shows its training colours (green = done, yellow = no face
or more than one face, red = failed), and AIstyCARE then checks Aisty's list
of known faces and says whether it worked. Consent is required for every
person. Face data stays on the robot; AIstyCARE stores only the names.

Recognition: Aisty reports each face it sees over its WebSocket. A known
face gets a friendly greeting (at most once per 10 minutes per person); an
unknown face becomes an UNRECOGNIZED_PERSON safety detection (tier 1),
which is spoken and shown in the dashboard. Nothing is recorded as video.
"""

import json
import re
import threading
import time

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger

logger = setup_logger("AIstyCARE.Faces")

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9 _'-]{0,29}$")
TRAINING_SECONDS = 20
GREET_EVERY_SECONDS = 600
UNKNOWN_LABELS = {"unknown person", "unknown", ""}


class FaceService:

    def __init__(self, robot, notifications=None, detection_pipeline=None, websocket_connect=None,
                 sleep=None, monotonic=None):
        self.robot = robot
        self.notifications = notifications
        self.detection_pipeline = detection_pipeline
        self._connect = websocket_connect
        self._sleep = sleep or time.sleep
        self._mono = monotonic or time.monotonic
        self._last_seen = {}
        self._thread = None
        self._stop = threading.Event()
        self.training = None
        self.recognition_enabled = False
        self.last_event = None

    @property
    def supported(self):
        return callable(getattr(self.robot, "known_faces", None))

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def list_faces(self):
        if not self.supported:
            return {"success": False, "error": "Face recognition needs the real Aisty (ROBOT_MODE=REAL)."}
        faces = self.robot.known_faces()
        if faces is None:
            return {"success": False, "error": "Could not read Aisty's known faces."}
        return {"success": True, "faces": sorted(faces)}

    def train(self, name, consent_confirmed):
        """Start training in the background; the result is announced and notified."""
        if not self.supported:
            return {"success": False, "error": "Face recognition needs the real Aisty (ROBOT_MODE=REAL)."}
        if consent_confirmed is not True:
            return {"success": False, "error": "The person must agree to having their face learned (consent required)."}
        name = " ".join(str(name or "").split())
        if not NAME.fullmatch(name):
            return {"success": False, "error": "Name must be 1-30 letters, digits, spaces, ' or -, starting with a letter."}
        if self.training is not None:
            return {"success": False, "error": "Face training is already active."}
        known = self.robot.known_faces() or []
        if any(k.lower() == name.lower() for k in known):
            return {"success": False, "error": f"{name} is already known. Remove the face first to retrain."}
        self.training = name
        self._notify(f"Face training started for {name}.", "INFO",
                     speak=f"Hi {name}. Please look at me and keep still for a few seconds.", moment="LISTENING")
        threading.Thread(target=self._finish_training, args=(name,), daemon=True).start()
        return {"success": True, "status": "TRAINING", "name": name, "seconds": TRAINING_SECONDS}

    def _finish_training(self, name):
        try:
            self._sleep(1.5)  # let Aisty finish speaking before its camera starts
            if not self.robot.start_face_training(name):
                self._notify(f"Face training for {name} could not start.", "WARNING",
                             speak="Sorry, I couldn't start face training.", moment="WORRIED")
                return
            waited = 0
            while waited < TRAINING_SECONDS:
                self._sleep(2)
                waited += 2
                if any(k.lower() == name.lower() for k in (self.robot.known_faces() or [])):
                    self._notify(f"Face training successful: {name}.", "SUCCESS",
                                 speak=f"Face training successful. Nice to meet you, {name}!", moment="CELEBRATE")
                    return
            self.robot.cancel_face_training()
            self._notify(f"Face training failed for {name}.", "WARNING",
                         speak=("Face training failed. Please face me in good light, with only one person "
                                "in view, and try again."), moment="SAD")
        except Exception as exc:
            handle_error("Faces.Training", exc)
        finally:
            self.training = None
            if self.recognition_enabled:  # training pauses Aisty's recognition; keep the camera on
                try:
                    self.robot.set_face_recognition(True)
                except Exception as exc:
                    handle_error("Faces.Training", exc)

    def forget(self, name):
        if not self.supported:
            return {"success": False, "error": "Face recognition needs the real Aisty (ROBOT_MODE=REAL)."}
        if not self.robot.forget_face(name):
            return {"success": False, "error": "Aisty could not remove that face."}
        self._notify(f"Face removed: {name}.", "INFO", speak=f"I've forgotten {name}'s face.")
        return {"success": True, "removed": name}

    # ------------------------------------------------------------------
    # Recognition
    # ------------------------------------------------------------------

    def set_recognition(self, enabled, announce=True):
        if not self.supported:
            return {"success": False, "error": "Face recognition needs the real Aisty (ROBOT_MODE=REAL)."}
        if enabled:
            if not self.robot.set_face_recognition(True):
                return {"success": False, "error": "Aisty could not start face recognition."}
            self.recognition_enabled = True
            self._start_listener()
            self._notify("Face recognition is on.", "INFO", speak="Face recognition is on." if announce else None)
        else:
            self.recognition_enabled = False
            self._stop.set()
            self.robot.set_face_recognition(False)
            self._notify("Face recognition is off.", "INFO", speak="Face recognition is off.")
        return {"success": True, "enabled": self.recognition_enabled}

    def handle_face(self, label):
        """React to one recognition result from Aisty."""
        label = str(label or "").strip()
        now = self._mono()
        key = label.lower() or "unknown person"
        if now - self._last_seen.get(key, -1e9) < GREET_EVERY_SECONDS:
            return None
        self._last_seen[key] = now
        if key in UNKNOWN_LABELS:
            self.last_event = {"type": "UNKNOWN"}
            if self.detection_pipeline is not None:
                return self.detection_pipeline.ingest("UNRECOGNIZED_PERSON", 0.8, "MISTY_FACE_RECOGNITION")
            self._notify("Unknown person seen.", "WARNING", speak=None)
            return {"decision": "NOTIFIED"}
        self.last_event = {"type": "KNOWN", "name": label}
        self._notify(f"Recognised {label}.", "INFO", speak=f"Hello {label}! Good to see you.", moment="GREET_FRIEND")
        return {"decision": "GREETED", "name": label}

    def _start_listener(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._listen, name="MistyFaceEvents", daemon=True)
        self._thread.start()

    def _listen(self):
        connect = self._connect
        if connect is None:
            from websockets.sync.client import connect
        while not self._stop.is_set():
            try:
                with connect(self.robot.pubsub_url, open_timeout=5) as socket:
                    socket.send(json.dumps({"Operation": "subscribe", "Type": "FaceRecognition",
                                            "DebounceMs": 1500, "EventName": "MistyCareFaces"}))
                    while not self._stop.is_set():
                        try:
                            raw = socket.recv(timeout=1)
                        except TimeoutError:
                            continue
                        message = self._parse(raw)
                        if message is not None:
                            self.handle_face(message)
            except Exception as exc:
                if self._stop.is_set():
                    break
                handle_error("Faces.Listener", exc)
                self._sleep(5)

    @staticmethod
    def _parse(raw):
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return None
        message = data.get("message") if isinstance(data, dict) else None
        if isinstance(message, dict) and "label" in message:
            return message.get("label")
        return None  # registration acknowledgements and other messages

    def get_status(self):
        return {"module": "FaceService", "supported": self.supported, "training": self.training,
                "recognition_enabled": self.recognition_enabled, "last_event": self.last_event}

    def shutdown(self):
        self._stop.set()
        return {"success": True}

    def _notify(self, title, level, speak=None, moment=None):
        if self.notifications is not None:
            self.notifications.notify(title, level=level, category="FACES", speak=speak, moment=moment)
