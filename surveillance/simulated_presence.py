"""Explicit, temporary user-simulated presence for offline development."""

from datetime import datetime, timedelta, timezone
from threading import RLock


class SimulatedPresenceService:
    """Provide expiring presence state without implying sensor detection."""

    SOURCE = "SIMULATED_USER_INPUT"

    def __init__(self, mode="SIMULATION", clock=None):
        self.mode = str(mode).strip().upper()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = RLock()
        self._status = "UNKNOWN"
        self._expires_at = None

    def set_presence(self, present, duration_minutes=15):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Simulated presence is available only in simulation mode."}
        if not isinstance(present, bool):
            return {"success": False, "error": "present must be a boolean."}
        if (not isinstance(duration_minutes, int) or isinstance(duration_minutes, bool)
                or not 1 <= duration_minutes <= 120):
            return {"success": False, "error": "duration_minutes must be an integer from 1 to 120."}
        with self._lock:
            if present:
                self._status = "PRESENT"
                self._expires_at = self._now() + timedelta(minutes=duration_minutes)
            else:
                self._status = "ABSENT"
                self._expires_at = None
            return {"success": True, **self.get_status()}

    def is_present(self):
        with self._lock:
            self._expire_if_needed()
            return self._status == "PRESENT"

    def get_status(self):
        with self._lock:
            self._expire_if_needed()
            return {
                "module": "SimulatedPresenceService",
                "mode": self.mode,
                "status": self._status,
                "source": self.SOURCE if self._status != "UNKNOWN" else None,
                "expires_at": self._expires_at.isoformat() if self._expires_at else None,
                "sensor_detection_available": False,
            }

    def _expire_if_needed(self):
        if self._status == "PRESENT" and self._expires_at is not None and self._now() >= self._expires_at:
            self._status = "UNKNOWN"
            self._expires_at = None

    def _now(self):
        current = self._clock()
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("clock must return a timezone-aware datetime.")
        return current.astimezone(timezone.utc)
