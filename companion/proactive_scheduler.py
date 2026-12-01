"""Managed poller for explicitly enabled proactive check-ins."""

import threading

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class ProactiveEngagementScheduler:
    def __init__(self, service, presence_provider, quiet_hours_provider, interval_seconds=30):
        if service is None or not callable(getattr(service, "check_and_dispatch", None)):
            raise ValueError("A proactive engagement service is required.")
        if not callable(presence_provider) or not callable(quiet_hours_provider):
            raise ValueError("Presence and quiet-hours providers are required.")
        if (not isinstance(interval_seconds, (int, float)) or isinstance(interval_seconds, bool)
                or not 5 <= interval_seconds <= 3600):
            raise ValueError("interval_seconds must be from 5 to 3600.")
        self.logger = setup_logger("MistyCare.ProactiveEngagementScheduler")
        self.service = service
        self.presence_provider = presence_provider
        self.quiet_hours_provider = quiet_hours_provider
        self.interval_seconds = float(interval_seconds)
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._last_result = None

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"success": True, "message": "Proactive engagement scheduler is already running."}
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="MistyCareProactiveEngagementScheduler",
                daemon=True,
            )
            self._thread.start()
        return {"success": True, "message": "Proactive engagement scheduler started."}

    def stop(self, timeout=5):
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout < 0:
            return {"success": False, "error": "timeout must be a non-negative number."}
        with self._lock:
            thread = self._thread
            if thread is None or not thread.is_alive():
                return {"success": True, "message": "Proactive engagement scheduler is already stopped."}
            self._stop_event.set()
        thread.join(timeout=timeout)
        if thread.is_alive():
            return {"success": False, "error": "Proactive engagement scheduler did not stop before timeout."}
        return {"success": True, "message": "Proactive engagement scheduler stopped."}

    def _run(self):
        while not self._stop_event.is_set():
            presence = False
            quiet_hours = True
            try:
                presence = self.presence_provider() is True
            except Exception:
                handle_error("ProactiveEngagementScheduler.Presence", RuntimeError("Presence remains unknown."))
            try:
                quiet_hours = self.quiet_hours_provider() is True
            except Exception:
                handle_error("ProactiveEngagementScheduler.QuietHours", RuntimeError("Check-in deferred after quiet-hours lookup failure."))
            try:
                self._last_result = self.service.check_and_dispatch(
                    presence_available=presence,
                    quiet_hours_active=quiet_hours,
                )
            except Exception:
                handle_error("ProactiveEngagementScheduler", RuntimeError("Polling iteration failed."))
            self._stop_event.wait(self.interval_seconds)

    def get_status(self):
        thread = self._thread
        return {
            "module": "ProactiveEngagementScheduler",
            "running": thread is not None and thread.is_alive(),
            "interval_seconds": self.interval_seconds,
            "last_check_success": self._last_result.get("success") if isinstance(self._last_result, dict) else None,
            "last_dispatch": self._last_result.get("dispatched") if isinstance(self._last_result, dict) else None,
            "last_reason": self._last_result.get("reason") if isinstance(self._last_result, dict) else None,
        }
