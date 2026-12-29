# ==========================================
# AISTYCARE - CAMERA SAFETY AND MOOD (always on)
# Owner request 2026-12-07/08: "Camera can do face recognition (unknown person
# + sentiment) and safety detection (fall / unwell / ...)"; approved 2026-12-08.
# ==========================================

"""Look at Aisty's camera every 1-2 seconds (a picture takes ~1.7 s on the
owner's robot) and spot falls, long lying still and the person's mood.

Pipeline (all on this computer, offline):
- Aisty's RGB camera -> one JPEG in memory (``robot.take_picture``);
- MediaPipe pose (``pose_landmarker_lite.task``) -> torso angle and height;
- MediaPipe face detector (``blaze_face_short_range.tflite``) -> face box;
- FER+ (``emotion-ferplus-8.onnx``, onnxruntime) -> 8 emotion scores.

Rules:
- Fall: the existing temporal ``FallDetector`` runs on the pose history. Aisty's
  camera gives about one frame a second, so a second rule also counts a fall
  when someone seen upright is, within 20 s, lying clearly lower in the
  picture for 8 s or more.
  Either goes to the safety pipeline as FALL_SUSPECTED (spoken alert, tier 1).
- Lying still for 2 minutes (no fall seen): a gentle check, not an alarm.
- Mood: sad, fearful or pained-looking faces in most of the last 5 frames
  -> a gentle wellbeing check (at most every 30 minutes); a clearly happy
  face -> Aisty smiles back (at most every 10 minutes).

Privacy: images are never saved or sent anywhere; only labels and times are
kept, in memory. Fire and smoke by camera are not attempted (Aisty's
microphone listens for smoke alarms instead).
"""

import math
import threading
import time
from collections import deque
from pathlib import Path

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger
from surveillance.fall_detector import FallDetector

logger = setup_logger("AIstyCARE.Vision")

EMOTIONS = ("neutral", "happy", "surprise", "sad", "anger", "disgust", "fear", "contempt")
UPSET = {"sad", "fear", "disgust"}
UPRIGHT_MAX, LYING_MIN = 45, 60
SLOW_FALL_LYING_S = 8       # lying this long after being upright = suspected fall
SLOW_FALL_WINDOW_S = 20     # ... if upright was seen this recently before lying
SLOW_FALL_DROP = 0.15       # ... and the hips are now this much lower in the picture
LYING_CHECK_S = 120         # lying still this long without a fall = gentle check
MOOD_CHECK_EVERY_S = 1800
SMILE_BACK_EVERY_S = 600
LYING_CHECK_EVERY_S = 1800


class VisionModels:
    """MediaPipe pose + face detection and FER+ emotions (loaded once)."""

    def __init__(self, model_dir):
        model_dir = Path(model_dir)
        import os
        os.environ.setdefault("GLOG_minloglevel", "2")  # keep MediaPipe's start-up chatter out of the console
        import cv2
        import numpy as np
        import mediapipe as mp
        import onnxruntime as ort
        from mediapipe.tasks.python import BaseOptions, vision

        self.cv2, self.np, self.mp = cv2, np, mp
        self.pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_dir / "pose_landmarker_lite.task")),
            running_mode=vision.RunningMode.IMAGE, num_poses=1))
        self.face = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
            base_options=BaseOptions(model_asset_path=str(model_dir / "blaze_face_short_range.tflite")),
            running_mode=vision.RunningMode.IMAGE, min_detection_confidence=0.6))
        self.emotion = ort.InferenceSession(str(model_dir / "emotion-ferplus-8.onnx"),
                                            providers=["CPUExecutionProvider"])
        self.emotion_input = self.emotion.get_inputs()[0].name

    def analyse(self, jpeg_bytes):
        """JPEG bytes -> {"pose": {...} or None, "emotion": {...} or None}."""
        np, cv2 = self.np, self.cv2
        image = cv2.imdecode(np.frombuffer(jpeg_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return None
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        frame = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        result = {"pose": None, "emotion": None}

        poses = self.pose.detect(frame).pose_landmarks
        if poses:
            lm = poses[0]
            shoulders = [lm[11], lm[12]]
            hips = [lm[23], lm[24]]
            sx, sy = sum(p.x for p in shoulders) / 2, sum(p.y for p in shoulders) / 2
            hx, hy = sum(p.x for p in hips) / 2, sum(p.y for p in hips) / 2
            visibility = sum(getattr(p, "visibility", 0.0) or 0.0 for p in shoulders + hips) / 4
            # 0 = torso upright, 90 = lying flat (image height and width have different scales)
            dx, dy = (sx - hx) * image.shape[1], (sy - hy) * image.shape[0]
            angle = math.degrees(math.atan2(abs(dx), abs(dy))) if (dx or dy) else 0.0
            result["pose"] = {"torso_angle": round(angle, 1), "torso_y": round(min(1.0, max(0.0, hy)), 3),
                              "confidence": round(max(0.0, min(1.0, visibility)), 3)}

        faces = self.face.detect(frame).detections
        if faces:
            box = max(faces, key=lambda d: d.bounding_box.width * d.bounding_box.height).bounding_box
            x0, y0 = max(0, box.origin_x), max(0, box.origin_y)
            crop = image[y0:y0 + box.height, x0:x0 + box.width]
            if crop.size:
                gray = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (64, 64)).astype(np.float32)
                scores = self.emotion.run(None, {self.emotion_input: gray.reshape(1, 1, 64, 64)})[0][0]
                exp = np.exp(scores - scores.max())
                probs = exp / exp.sum()
                best = int(probs.argmax())
                result["emotion"] = {"label": EMOTIONS[best], "score": round(float(probs[best]), 3),
                                     "scores": {EMOTIONS[i]: round(float(p), 3) for i, p in enumerate(probs)}}
        return result


class VisionService:

    def __init__(self, robot, models_factory=None, detection_pipeline=None, on_mood=None,
                 interval=1.0, enabled=True, clock=None, busy_provider=None):
        self.robot = robot
        self._models_factory = models_factory
        self.models = None
        self.detection_pipeline = detection_pipeline
        self.on_mood = on_mood            # callback(kind): "UPSET", "HAPPY", "LYING_STILL"
        self.busy_provider = busy_provider
        self.interval = max(0.3, float(interval))
        self.enabled = bool(enabled)
        self._clock = clock or time.monotonic
        self._stop = threading.Event()
        self._thread = None
        self.fall_detector = FallDetector()
        self.poses = deque(maxlen=60)     # (t, torso_y, torso_angle, confidence)
        self.moods = deque(maxlen=5)
        self.last = {"time": None, "person": False, "posture": None, "mood": None}
        self.frames = 0
        self.error = None
        self._last_upright = None
        self._upright_y = 0.0
        self._lying_since = None
        self._fall_reported_at = -1e9
        self._failures, self._backoff_until = 0, -1e9
        self._sent = {"UPSET": -1e9, "HAPPY": -1e9, "LYING_STILL": -1e9}

    # ------------------------------------------------------------------
    def start(self):
        if not self.enabled or not callable(getattr(self.robot, "take_picture", None)):
            return {"success": False, "error": "Camera analysis needs the real Aisty."}
        if self._thread is not None and self._thread.is_alive():
            return {"success": True}
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="MistyVision", daemon=True)
        self._thread.start()
        return {"success": True}

    def stop(self):
        self._stop.set()
        return {"success": True}

    def _load(self):
        if self.models is None:
            self.models = self._models_factory()
        return self.models

    def _run(self):
        try:
            self._load()
        except Exception as exc:
            self.error = "Vision models could not load (check models/vision and the packages)."
            handle_error("Vision", exc)
            return
        while not self._stop.is_set():
            started = self._clock()
            try:
                if self.enabled:
                    self.step()
            except Exception as exc:
                handle_error("Vision", exc)
            self._stop.wait(max(0.05, self.interval - (self._clock() - started)))

    def step(self):
        """Take one picture and analyse it."""
        if self._clock() < self._backoff_until:
            return None
        jpeg = self.robot.take_picture(width=320, height=240)  # enough for pose/faces at 1-3 m, far lighter for Aisty
        if not jpeg:
            self.error = "No picture from Aisty's camera."
            self._failures += 1
            # Don't hammer a busy robot: 10 s pause, 60 s after 5 failures in a row.
            self._backoff_until = self._clock() + (60 if self._failures >= 5 else 10)
            return None
        self._failures = 0
        analysis = self._load().analyse(jpeg)
        if analysis is None:
            self.error = "Picture could not be decoded."
            return None
        self.error = None
        return self.observe(analysis, self._clock())

    # ------------------------------------------------------------------
    def observe(self, analysis, now):
        """Apply the rules to one analysed frame (public for tests). Returns events raised."""
        self.frames += 1
        events = []
        pose, emotion = analysis.get("pose"), analysis.get("emotion")
        posture = None
        if pose and pose["confidence"] >= FallDetector.MIN_KEYPOINT_CONFIDENCE:
            angle = pose["torso_angle"]
            posture = "upright" if angle < UPRIGHT_MAX else "lying" if angle >= LYING_MIN else "bending"
            self.poses.append({"t": now, "torso_y": pose["torso_y"], "torso_angle": angle,
                               "confidence": pose["confidence"]})
            if posture == "upright":
                self._last_upright, self._upright_y, self._lying_since = now, pose["torso_y"], None
            elif posture == "lying":
                if self._lying_since is None:
                    self._lying_since = now
                events += self._check_fall(now)
                lying_for = now - self._lying_since
                if (lying_for >= LYING_CHECK_S and not events
                        and self._due("LYING_STILL", now, LYING_CHECK_EVERY_S)):
                    events.append(self._mood("LYING_STILL", now))
        if emotion:
            self.moods.append(emotion["label"])
            upset = sum(1 for m in self.moods if m in UPSET)
            if len(self.moods) >= 3 and upset >= 3 and self._due("UPSET", now, MOOD_CHECK_EVERY_S):
                events.append(self._mood("UPSET", now))
            elif emotion["label"] == "happy" and emotion["score"] >= 0.7 and self._due("HAPPY", now, SMILE_BACK_EVERY_S):
                events.append(self._mood("HAPPY", now))
        self.last = {"time": now, "person": bool(pose or emotion), "posture": posture,
                     "mood": emotion["label"] if emotion else None}
        return [e for e in events if e]

    def _check_fall(self, now):
        if now - self._fall_reported_at < 120:
            return []
        frames = [p for p in self.poses if now - p["t"] <= 30]
        t0 = frames[0]["t"] if frames else now
        result = self.fall_detector.classify([{**p, "t": round(p["t"] - t0 + 0.001, 3)} for p in frames]) \
            if len(frames) >= FallDetector.MIN_FRAMES else {"fall_suspected": False}
        confidence = result.get("confidence", 0) if result.get("fall_suspected") else 0
        lying_for = now - self._lying_since
        dropped = bool(self.poses) and self.poses[-1]["torso_y"] - self._upright_y >= SLOW_FALL_DROP
        if not confidence and self._last_upright is not None and lying_for >= SLOW_FALL_LYING_S \
                and self._lying_since - self._last_upright <= SLOW_FALL_WINDOW_S and dropped:
            # upright, then lying lower down for 8 s+ (Aisty's camera gives ~1 frame/s,
            # too slow for the descent-speed rule alone)
            confidence = 0.75
        if not confidence:
            return []
        self._fall_reported_at = now
        logger.warning("Camera: suspected fall (confidence %.2f)", confidence)
        if self.detection_pipeline is not None:
            self.detection_pipeline.ingest("FALL_SUSPECTED", float(min(0.99, max(0.6, confidence))),
                                           "MISTY_CAMERA_POSE")
        return ["FALL_SUSPECTED"]

    def _due(self, kind, now, every):
        return now - self._sent[kind] >= every

    def _mood(self, kind, now):
        self._sent[kind] = now
        try:
            if self.busy_provider and self.busy_provider() and kind != "LYING_STILL":
                return None
            if self.on_mood is not None:
                self.on_mood(kind)
        except Exception as exc:
            handle_error("Vision.Mood", exc)
        return kind

    def get_status(self):
        alive = bool(self._thread and self._thread.is_alive())
        return {"module": "VisionService", "enabled": self.enabled, "running": alive,
                "frames_analysed": self.frames, "error": self.error, "last": dict(self.last),
                "interval_seconds": self.interval,
                "privacy": "Pictures are analysed in memory and never saved or sent anywhere."}
