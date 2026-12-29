# ==========================================
# AISTYCARE - DETECTION INGESTION PIPELINE
# Roadmap 3.2 - 3.8, 3.12 (detection logic layer)
# ==========================================

"""Turn raw detector outputs into reviewed-later safety events.

Detectors (camera / microphone models, the T3 audio detector, the fall
classifier, or simulated input) report ``(type, confidence)``. This layer
applies per-type policy, then records a NEEDS_REVIEW safety event:

- confidence threshold (below it the detection is ignored and counted),
- temporal confirmation (N hits inside a time window, per type and zone),
- duplicate suppression (cooldown after an event was recorded),
- severity mapping from confidence,
- an escalation *recommendation* for HIGH/CRITICAL events.

It never confirms an emergency, never alerts anyone and never escalates
on its own: a human reviews every event (3.3, 12.4).
"""

import math
import re
import threading
import time
from collections import defaultdict, deque

from monitoring.logger import setup_logger


class DetectionProfile:
    def __init__(self, min_confidence, confirmations, window_seconds, cooldown_seconds,
                 severity_bands, limitation):
        self.min_confidence = min_confidence
        self.confirmations = confirmations
        self.window_seconds = window_seconds
        self.cooldown_seconds = cooldown_seconds
        self.severity_bands = severity_bands  # [(min_confidence, severity)], highest first
        self.limitation = limitation

    def severity(self, confidence):
        for threshold, severity in self.severity_bands:
            if confidence >= threshold:
                return severity
        return self.severity_bands[-1][1]

    def as_dict(self):
        return {
            "min_confidence": self.min_confidence,
            "confirmations_required": self.confirmations,
            "confirmation_window_seconds": self.window_seconds,
            "cooldown_seconds": self.cooldown_seconds,
            "limitation": self.limitation,
        }


SUPPLEMENTARY = "Supplementary signal only; not a certified alarm and not a confirmed emergency."

PROFILES = {
    "VISUAL_SMOKE": DetectionProfile(0.5, 2, 10, 300, [(0.8, "HIGH"), (0, "MEDIUM")],
                                     "Camera smoke detection is supplementary; it never replaces a certified smoke alarm."),
    "VISUAL_FLAME": DetectionProfile(0.5, 2, 10, 300, [(0.85, "CRITICAL"), (0, "HIGH")],
                                     "Camera flame detection is supplementary; it never replaces a certified fire alarm."),
    "SMOKE_ALARM": DetectionProfile(0.6, 1, 0, 120, [(0, "CRITICAL")],
                                    "Hearing an alarm pattern does not confirm a fire; the alarm itself is authoritative."),
    "SCREAM": DetectionProfile(0.6, 1, 0, 60, [(0.85, "HIGH"), (0, "MEDIUM")], SUPPLEMENTARY),
    "CRASH": DetectionProfile(0.6, 1, 0, 60, [(0.85, "MEDIUM"), (0, "LOW")], SUPPLEMENTARY),
    "GLASS_BREAK": DetectionProfile(0.7, 1, 0, 60, [(0.85, "HIGH"), (0, "MEDIUM")], SUPPLEMENTARY),
    "FALL_SUSPECTED": DetectionProfile(0.6, 1, 0, 120, [(0.8, "CRITICAL"), (0, "HIGH")],
                                       "Fall classification can mistake lying down or bending for a fall; verify with the person."),
    "DANGEROUS_ACTION": DetectionProfile(0.6, 2, 10, 120, [(0.8, "HIGH"), (0, "MEDIUM")], SUPPLEMENTARY),
    "UNRECOGNIZED_PERSON": DetectionProfile(0.6, 2, 15, 600, [(0, "MEDIUM")],
                                            "Not recognising someone does not mean they are an intruder."),
    "NIGHT_MOVEMENT": DetectionProfile(0.5, 2, 30, 600, [(0, "LOW")], SUPPLEMENTARY),
}

ESCALATION_RECOMMENDED = {"HIGH", "CRITICAL"}


class DetectionPipeline:

    _TEXT = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")

    def __init__(self, event_service, clock=None, profiles=None, on_record=None):
        self.logger = setup_logger("AIstyCARE.DetectionPipeline")
        self.event_service = event_service
        self.profiles = dict(profiles or PROFILES)
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._hits = defaultdict(deque)       # (type, zone) -> timestamps
        self._last_recorded = {}              # (type, zone) -> timestamp
        self._counts = defaultdict(lambda: defaultdict(int))
        self.on_record = on_record if callable(on_record) else None

    def ingest(self, detection_type, confidence, source, zone=None):
        """Apply policy to one detector output. Returns the decision taken."""
        if not isinstance(detection_type, str) or detection_type.strip().upper() not in self.profiles:
            return {"success": False, "error": "Unsupported detection type."}
        detection_type = detection_type.strip().upper()
        if (not isinstance(confidence, (int, float)) or isinstance(confidence, bool)
                or not math.isfinite(confidence) or not 0 <= confidence <= 1):
            return {"success": False, "error": "confidence must be a finite number from 0 to 1."}
        if not isinstance(source, str) or not self._TEXT.fullmatch(source):
            return {"success": False, "error": "source must be 1-100 letters, digits or _.:- characters."}
        if zone is not None and (not isinstance(zone, str) or not self._TEXT.fullmatch(zone)):
            return {"success": False, "error": "zone must be 1-100 letters, digits or _.:- characters."}

        profile = self.profiles[detection_type]
        key = (detection_type, zone)
        now = self._clock()
        with self._lock:
            counts = self._counts[detection_type]
            counts["received"] += 1
            if confidence < profile.min_confidence:
                counts["ignored_low_confidence"] += 1
                return self._decision("IGNORED_LOW_CONFIDENCE", detection_type, profile)

            hits = self._hits[key]
            hits.append(now)
            while hits and now - hits[0] > profile.window_seconds:
                hits.popleft()
            if len(hits) < profile.confirmations:
                counts["pending_confirmation"] += 1
                return self._decision("PENDING_CONFIRMATION", detection_type, profile,
                                      hits=len(hits))

            last = self._last_recorded.get(key)
            if last is not None and now - last < profile.cooldown_seconds:
                counts["suppressed_duplicate"] += 1
                return self._decision("SUPPRESSED_DUPLICATE", detection_type, profile,
                                      seconds_since_last_event=round(now - last, 1))
            hit_count = len(hits)
            hits.clear()
            self._last_recorded[key] = now

        severity = profile.severity(confidence)
        details = f"detector={source}; confirmations={hit_count}"
        if zone:
            details += f"; zone={zone}"
        details += f"; limitation: {profile.limitation}"
        result = self.event_service.record_observation(
            event_type=detection_type, severity=severity, confidence=float(confidence),
            source=source, details=details,
        )
        if not result.get("success"):
            with self._lock:
                self._last_recorded.pop(key, None)
                self._counts[detection_type]["record_failed"] += 1
            return {"success": False, "error": "Safety event could not be recorded."}
        with self._lock:
            self._counts[detection_type]["recorded"] += 1
        self.logger.info("Detection recorded for review. Type: %s; severity: %s.", detection_type, severity)
        if self.on_record is not None:
            try:
                self.on_record(detection_type, severity, result["event"]["id"])
            except Exception:
                pass
        return self._decision(
            "RECORDED", detection_type, profile,
            event=result["event"], severity=severity,
            escalation_recommended=severity in ESCALATION_RECOMMENDED,
        )

    @staticmethod
    def _decision(decision, detection_type, profile, **extra):
        return {
            "success": True,
            "decision": decision,
            "detection_type": detection_type,
            "limitation": profile.limitation,
            "emergency_confirmed": False,
            "external_alert_sent": False,
            "human_review_required": decision == "RECORDED",
            **extra,
        }

    def get_status(self):
        with self._lock:
            counts = {k: dict(v) for k, v in self._counts.items()}
        return {
            "module": "DetectionPipeline",
            "profiles": {name: profile.as_dict() for name, profile in self.profiles.items()},
            "statistics": counts,
            "automatic_alerts": False,
        }
