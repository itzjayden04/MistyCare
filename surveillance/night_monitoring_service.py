"""Simulation-only night window and manually entered observation workflow."""

import math
import re
from datetime import datetime, timezone

from database.night_monitoring_repository import NightMonitoringRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class NightMonitoringService:
    OBSERVATION_TYPES = {"MOVEMENT", "PERSON_PRESENCE", "NO_ACTIVITY"}
    SEVERITIES = {"INFO", "LOW", "MEDIUM", "HIGH"}
    _TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    def __init__(self, event_service, repository=None, mode="SIMULATION"):
        self.logger = setup_logger("AIstyCARE.NightMonitoring")
        self.event_service = event_service
        self.repository = repository or NightMonitoringRepository()
        self.mode = str(mode).strip().upper()

    def get_settings(self, now=None):
        try:
            settings = self.repository.get()
            return {
                "success": True,
                "settings": settings,
                "active_now": self._is_active(settings, now),
                "timezone": "WINDOWS_LOCAL",
                "sensor_detection_available": False,
            }
        except Exception:
            handle_error("NightMonitoring", RuntimeError("Night-monitoring settings could not be loaded."))
            return {"success": False, "error": "Night-monitoring settings are unavailable."}

    def update_settings(self, enabled, start_local, end_local, alert_on_movement, alert_on_presence):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Night-monitoring configuration is restricted to simulation mode."}
        if not isinstance(enabled, bool) or not isinstance(alert_on_movement, bool) or not isinstance(alert_on_presence, bool):
            return {"success": False, "error": "enabled and alert policy fields must be booleans."}
        if not isinstance(start_local, str) or self._TIME.fullmatch(start_local) is None:
            return {"success": False, "error": "start_local must use 24-hour HH:MM format."}
        if not isinstance(end_local, str) or self._TIME.fullmatch(end_local) is None:
            return {"success": False, "error": "end_local must use 24-hour HH:MM format."}
        if enabled and start_local == end_local:
            return {"success": False, "error": "Enabled night monitoring must have different start and end times."}
        try:
            settings = self.repository.save(enabled, start_local, end_local, alert_on_movement, alert_on_presence)
            return {"success": True, "settings": settings, "active_now": self._is_active(settings)}
        except Exception:
            handle_error("NightMonitoring", RuntimeError("Night-monitoring settings could not be saved."))
            return {"success": False, "error": "Night-monitoring settings could not be saved."}

    def record_simulated_observation(self, observation_type, confidence, severity="LOW", observed_at=None):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Simulated night observations are restricted to simulation mode."}
        if not isinstance(observation_type, str) or observation_type.strip().upper() not in self.OBSERVATION_TYPES:
            return {"success": False, "error": "Unsupported night observation type."}
        observation_type = observation_type.strip().upper()
        if not isinstance(severity, str) or severity.strip().upper() not in self.SEVERITIES:
            return {"success": False, "error": "Unsupported observation severity."}
        severity = severity.strip().upper()
        if (not isinstance(confidence, (int, float)) or isinstance(confidence, bool)
                or not math.isfinite(confidence) or not 0 <= confidence <= 1):
            return {"success": False, "error": "confidence must be a finite number from 0 to 1."}
        try:
            instant = datetime.now().astimezone() if observed_at is None else self._local_datetime(observed_at)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        try:
            settings = self.repository.get()
            if not self._is_active(settings, instant):
                return {"success": False, "error": "Night monitoring is disabled or outside its configured window."}
            if observation_type == "NO_ACTIVITY":
                return {"success": True, "event": None, "operator_attention_recommended": False,
                        "automatically_detected": False, "sensor_detection_available": False}

            event_type = "NIGHT_MOVEMENT" if observation_type == "MOVEMENT" else "PERSON_PRESENCE"
            alert_setting = "alert_on_movement" if observation_type == "MOVEMENT" else "alert_on_presence"
            result = self.event_service.record_observation(
                event_type=event_type,
                severity=severity,
                confidence=confidence,
                source="SIMULATED_USER_INPUT",
                observed_at=instant.astimezone(timezone.utc),
            )
            if not result.get("success"):
                return result
            return {
                "success": True,
                "event": result["event"],
                "operator_attention_recommended": settings[alert_setting],
                "automatically_detected": False,
                "sensor_detection_available": False,
                "emergency_confirmed": False,
            }
        except Exception:
            handle_error("NightMonitoring", RuntimeError("Night observation could not be recorded."))
            return {"success": False, "error": "Night observation could not be recorded."}

    def _is_active(self, settings, now=None):
        if not settings["enabled"]:
            return False
        instant = datetime.now().astimezone() if now is None else self._local_datetime(now)
        current = instant.hour * 60 + instant.minute
        start = self._minutes(settings["start_local"])
        end = self._minutes(settings["end_local"])
        return start <= current < end if start < end else current >= start or current < end

    @staticmethod
    def _local_datetime(value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware.")
        return value.astimezone()

    @staticmethod
    def _minutes(value):
        hours, minutes = value.split(":", 1)
        return int(hours) * 60 + int(minutes)

    def get_status(self):
        settings = self.get_settings()
        return {
            "module": "NightMonitoringService",
            "available": self.repository is not None and self.event_service is not None,
            "enabled": settings.get("settings", {}).get("enabled", False),
            "active_now": settings.get("active_now", False),
            "mode": self.mode,
            "sensor_detection_available": False,
        }
