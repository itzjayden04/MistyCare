"""Persisted local quiet-hours policy for reminder delivery."""

import re
from datetime import datetime

from database.quiet_hours_repository import QuietHoursRepository


class QuietHoursService:
    """Defer due reminders during a configured local wall-clock window."""

    TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    def __init__(self, repository=None):
        self.repository = repository or QuietHoursRepository()

    def update_settings(self, enabled, start_local, end_local):
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean.")
        start_local = self._validate_time(start_local, "start_local")
        end_local = self._validate_time(end_local, "end_local")
        if enabled and start_local == end_local:
            raise ValueError("Enabled quiet hours must have different start and end times.")
        return {"success": True, "settings": self.repository.save(enabled, start_local, end_local)}

    def get_settings(self):
        settings = self.repository.get()
        return {
            "success": True,
            "settings": settings,
            "active_now": self.is_active(),
            "timezone": "WINDOWS_LOCAL",
        }

    def is_active(self, now=None):
        settings = self.repository.get()
        if not settings["enabled"]:
            return False
        if now is None:
            local_now = datetime.now().astimezone()
        else:
            if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
                raise ValueError("now must be a timezone-aware datetime.")
            local_now = now.astimezone()
        current_minutes = local_now.hour * 60 + local_now.minute
        start_minutes = cls_minutes(settings["start_local"])
        end_minutes = cls_minutes(settings["end_local"])
        if start_minutes < end_minutes:
            return start_minutes <= current_minutes < end_minutes
        return current_minutes >= start_minutes or current_minutes < end_minutes

    @classmethod
    def _validate_time(cls, value, field):
        if not isinstance(value, str) or cls.TIME_PATTERN.fullmatch(value) is None:
            raise ValueError(f"{field} must use 24-hour HH:MM format.")
        return value

    def get_status(self):
        result = self.get_settings()
        return {
            "module": "QuietHoursService",
            "available": True,
            "enabled": result["settings"]["enabled"],
            "start_local": result["settings"]["start_local"],
            "end_local": result["settings"]["end_local"],
            "active_now": result["active_now"],
            "timezone": result["timezone"],
        }


def cls_minutes(value):
    hours, minutes = value.split(":", 1)
    return int(hours) * 60 + int(minutes)
