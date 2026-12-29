# ==========================================
# AISTYCARE - FALL DETECTION (TEMPORAL CLASSIFIER)
# Roadmap 3.7
# ==========================================

"""Classify a short sequence of pose frames as a suspected fall or not.

Input comes from a pose estimator (camera, hardware-dependent). Each frame:

    {"t": seconds, "torso_y": 0..1 (0 = top of image, 1 = bottom),
     "torso_angle": degrees from vertical (0 upright, 90 lying),
     "confidence": 0..1 keypoint confidence}

Rules (fall = fast drop, then staying down):
- descent: torso_y rises by >= DROP within <= FAST_SECONDS while the torso
  tilts from upright (< UPRIGHT_MAX) to lying (>= LYING_MIN);
- stillness: the person then stays lying for >= STILL_SECONDS.

False-positive handling:
- a slow change to lying (descent slower than SLOW_SECONDS) is LYING_DOWN;
- getting back up within the stillness window is RECOVERED;
- frames with low keypoint confidence are ignored; too little usable data
  gives INSUFFICIENT_DATA rather than a guess.
"""

import math


class FallDetector:

    DROP = 0.25
    FAST_SECONDS = 1.0
    SLOW_SECONDS = 1.5
    UPRIGHT_MAX = 45
    LYING_MIN = 60
    STILL_SECONDS = 2.0
    MIN_KEYPOINT_CONFIDENCE = 0.5
    MIN_FRAMES = 5
    MAX_FRAMES = 600

    def classify(self, frames):
        try:
            frames = self._validate(frames)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        usable = [f for f in frames if f["confidence"] >= self.MIN_KEYPOINT_CONFIDENCE]
        if len(usable) < self.MIN_FRAMES:
            return self._result("INSUFFICIENT_DATA", 0.0, usable=len(usable))

        transition = self._find_transition(usable)
        if transition is None:
            return self._result("NO_FALL", 0.0, usable=len(usable))
        start, end, duration, drop = transition
        if duration > self.SLOW_SECONDS:
            return self._result("LYING_DOWN", 0.0, usable=len(usable), descent_seconds=duration)
        if duration > self.FAST_SECONDS:
            return self._result("NO_FALL", 0.0, usable=len(usable), descent_seconds=duration)

        after = [f for f in usable if f["t"] > usable[end]["t"]]
        lying_until = usable[end]["t"]
        for frame in after:
            if frame["torso_angle"] < self.UPRIGHT_MAX:
                return self._result("RECOVERED", 0.0, usable=len(usable), descent_seconds=duration,
                                    recovered_after_seconds=round(frame["t"] - usable[end]["t"], 2))
            if frame["torso_angle"] >= self.LYING_MIN:
                lying_until = frame["t"]
        still = lying_until - usable[end]["t"]
        if still < self.STILL_SECONDS:
            return self._result("PENDING_OBSERVATION", 0.0, usable=len(usable), descent_seconds=duration,
                                seconds_down=round(still, 2))

        speed_score = min(1.0, (self.FAST_SECONDS - duration) / self.FAST_SECONDS + 0.5)
        drop_score = min(1.0, drop / (self.DROP * 2))
        still_score = min(1.0, still / (self.STILL_SECONDS * 2))
        keypoints = sum(f["confidence"] for f in usable) / len(usable)
        confidence = round(min(0.99, (0.4 * speed_score + 0.3 * drop_score + 0.3 * still_score) * keypoints), 3)
        return self._result("FALL_SUSPECTED", confidence, usable=len(usable), descent_seconds=duration,
                            seconds_down=round(still, 2))

    def _find_transition(self, frames):
        """Earliest upright -> lying change with a large enough drop."""
        for i, first in enumerate(frames):
            if first["torso_angle"] >= self.UPRIGHT_MAX:
                continue
            for j in range(i + 1, len(frames)):
                frame = frames[j]
                if frame["torso_angle"] < self.UPRIGHT_MAX:
                    break  # still upright; a later start will be tried
                drop = frame["torso_y"] - first["torso_y"]
                if frame["torso_angle"] >= self.LYING_MIN and drop >= self.DROP:
                    # Use the last upright frame before the change as the start.
                    return i, j, round(frame["t"] - first["t"], 3), round(drop, 3)
        return None

    def _validate(self, frames):
        if not isinstance(frames, list) or not 1 <= len(frames) <= self.MAX_FRAMES:
            raise ValueError("frames must be a list of 1 to 600 pose frames.")
        clean, last_t = [], None
        for frame in frames:
            if not isinstance(frame, dict) or set(frame) - {"t", "torso_y", "torso_angle", "confidence"}:
                raise ValueError("Each frame needs only t, torso_y, torso_angle and confidence.")
            values = []
            for name, low, high in (("t", 0, 86400), ("torso_y", 0, 1), ("torso_angle", 0, 180), ("confidence", 0, 1)):
                value = frame.get(name)
                if (not isinstance(value, (int, float)) or isinstance(value, bool)
                        or not math.isfinite(value) or not low <= value <= high):
                    raise ValueError(f"{name} must be a number from {low} to {high}.")
                values.append(float(value))
            if last_t is not None and values[0] <= last_t:
                raise ValueError("Frame times must increase.")
            last_t = values[0]
            clean.append(dict(zip(("t", "torso_y", "torso_angle", "confidence"), values)))
        return clean

    @staticmethod
    def _result(classification, confidence, **extra):
        return {
            "success": True,
            "classification": classification,
            "fall_suspected": classification == "FALL_SUSPECTED",
            "confidence": confidence,
            "emergency_confirmed": False,
            "limitation": "Needs a pose estimator (camera). Verify with the person; lying down or "
                          "bending can look like a fall.",
            **extra,
        }
