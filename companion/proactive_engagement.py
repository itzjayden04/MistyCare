"""Opt-in, rate-limited and presence-gated companion check-ins."""

import re
from datetime import datetime, time, timezone

from database.proactive_engagement_repository import ProactiveEngagementRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class ProactiveEngagementService:
    """Dispatch a fixed gentle check-in only when all user policy gates pass."""

    CHECK_IN_TEXT = (
        "Would you like to chat or try a short activity? "
        "You can ignore this if now is not a good time."
    )
    TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    def __init__(self, speech_output=None, repository=None, mode="SIMULATION", clock=None):
        self.logger = setup_logger("MistyCare.ProactiveEngagement")
        self.speech_output = speech_output
        self.repository = repository or ProactiveEngagementRepository()
        self.mode = str(mode).strip().upper()
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def get_settings(self):
        try:
            settings = self.repository.get_settings(audit=True)
            settings = dict(settings)
            settings.pop("updated_at", None)
            return {"success": True, "settings": settings, "timezone": "WINDOWS_LOCAL"}
        except Exception:
            handle_error("ProactiveEngagement", RuntimeError("Proactive engagement settings could not be loaded."))
            return {"success": False, "error": "Proactive engagement settings are unavailable."}

    def update_settings(self, enabled, interval_minutes, daily_limit, start_local, end_local):
        if not isinstance(enabled, bool):
            return {"success": False, "error": "enabled must be a boolean."}
        if (not isinstance(interval_minutes, int) or isinstance(interval_minutes, bool)
                or not 60 <= interval_minutes <= 1440):
            return {"success": False, "error": "interval_minutes must be from 60 to 1440."}
        if (not isinstance(daily_limit, int) or isinstance(daily_limit, bool)
                or not 1 <= daily_limit <= 6):
            return {"success": False, "error": "daily_limit must be from 1 to 6."}
        start_local = self._validate_time(start_local, "start_local")
        end_local = self._validate_time(end_local, "end_local")
        if start_local is None or end_local is None:
            return {"success": False, "error": "Schedule times must use 24-hour HH:MM format."}
        if start_local == end_local:
            return {"success": False, "error": "Schedule start and end times must be different."}
        try:
            settings = self.repository.save_settings(
                enabled, interval_minutes, daily_limit, start_local, end_local
            )
            settings.pop("updated_at", None)
            return {"success": True, "settings": settings, "timezone": "WINDOWS_LOCAL"}
        except Exception:
            handle_error("ProactiveEngagement", RuntimeError("Proactive engagement settings could not be saved."))
            return {"success": False, "error": "Proactive engagement settings could not be saved."}

    def check_and_dispatch(self, presence_available=False, quiet_hours_active=False, now=None):
        if self.mode != "SIMULATION":
            return {"success": False, "dispatched": False, "reason": "SIMULATION_ONLY"}
        if self.speech_output is None:
            return {"success": False, "dispatched": False, "reason": "SPEECH_UNAVAILABLE"}
        if not isinstance(presence_available, bool) or not isinstance(quiet_hours_active, bool):
            return {"success": False, "dispatched": False, "reason": "INVALID_POLICY_STATE"}
        try:
            settings = self.repository.get_settings()
            current = self._as_utc(now) if now is not None else self._as_utc(self._clock())
            local_current = current.astimezone()
            within_window = self._within_window(
                local_current,
                settings["start_local"],
                settings["end_local"],
            )
            local_day_start = datetime.combine(local_current.date(), time.min, tzinfo=local_current.tzinfo)
            claim = self.repository.claim_due(
                now_utc=current,
                local_day_start_utc=local_day_start.astimezone(timezone.utc),
                interval_minutes=settings["interval_minutes"],
                daily_limit=settings["daily_limit"],
                within_window=within_window,
                presence_available=presence_available,
                quiet_hours_active=quiet_hours_active,
            )
            if not claim.get("claimed"):
                return {"success": True, "dispatched": False, "reason": claim.get("reason")}

            result = self.speech_output.speak(self.check_in_text(local_current))
            dispatched = isinstance(result, dict) and result.get("success") is True
            self.repository.complete_event(claim["event_id"], "DISPATCHED" if dispatched else "FAILED")
            return {
                "success": True,
                "dispatched": dispatched,
                "reason": "DISPATCHED" if dispatched else "SPEECH_OUTPUT_FAILED",
                "event_id": claim["event_id"],
            }
        except Exception:
            handle_error("ProactiveEngagement", RuntimeError("Proactive check-in could not be dispatched."))
            return {"success": False, "dispatched": False, "reason": "INTERNAL_ERROR"}

    @classmethod
    def check_in_text(cls, local_now):
        """Fixed, non-LLM check-in with a greeting for the local time of day."""
        hour = local_now.hour
        if 5 <= hour < 12:
            greeting = "Good morning!"
        elif 12 <= hour < 17:
            greeting = "Good afternoon!"
        elif 17 <= hour < 22:
            greeting = "Good evening!"
        else:
            greeting = "Hello!"
        return f"{greeting} {cls.CHECK_IN_TEXT}"

    def list_events(self, limit=50):
        try:
            return {"success": True, "events": self.repository.list_events(limit)}
        except Exception:
            handle_error("ProactiveEngagement", RuntimeError("Proactive engagement history could not be loaded."))
            return {"success": False, "events": [], "error": "Proactive engagement history is unavailable."}

    def get_status(self):
        try:
            settings = self.repository.get_settings()
            enabled = settings["enabled"]
        except Exception:
            handle_error("ProactiveEngagement", RuntimeError("Proactive engagement status lookup failed."))
            enabled = False
        return {
            "module": "ProactiveEngagementService",
            "mode": self.mode,
            "enabled": enabled,
            "simulation_only": True,
            "requires_explicit_presence": True,
            "uses_llm": False,
        }

    @staticmethod
    def _validate_time(value, field):
        if not isinstance(value, str) or ProactiveEngagementService.TIME_PATTERN.fullmatch(value) is None:
            return None
        return value

    @staticmethod
    def _within_window(local_now, start_local, end_local):
        current_minutes = local_now.hour * 60 + local_now.minute
        start_hour, start_minute = (int(part) for part in start_local.split(":"))
        end_hour, end_minute = (int(part) for part in end_local.split(":"))
        start = start_hour * 60 + start_minute
        end = end_hour * 60 + end_minute
        if start < end:
            return start <= current_minutes < end
        return current_minutes >= start or current_minutes < end

    @staticmethod
    def _as_utc(value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("now must be a timezone-aware datetime.")
        return value.astimezone(timezone.utc)
