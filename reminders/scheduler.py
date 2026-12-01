"""Background polling lifecycle for the reminder service."""

import threading

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class ReminderScheduler:
    """Poll due reminders on a managed worker thread.

    Presence defaults to unknown/absent. A presence provider must be explicitly
    injected to allow reminders configured as presence-required to be dispatched.
    """

    def __init__(
        self,
        reminder_service,
        presence_provider=None,
        interval_seconds=15,
        batch_size=50,
        quiet_hours_provider=None,
        busy_provider=None,
    ):
        self.logger = setup_logger("MistyCare.ReminderScheduler")
        if reminder_service is None or not callable(
            getattr(reminder_service, "deliver_due_reminders", None)
        ):
            raise ValueError("A reminder service is required.")
        if not isinstance(interval_seconds, (int, float)) or isinstance(interval_seconds, bool) or not 1 <= interval_seconds <= 3600:
            raise ValueError("interval_seconds must be between 1 and 3600.")
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be an integer from 1 to 100.")
        if presence_provider is not None and not callable(presence_provider):
            raise ValueError("presence_provider must be callable when provided.")
        if quiet_hours_provider is not None and not callable(quiet_hours_provider):
            raise ValueError("quiet_hours_provider must be callable when provided.")

        self.reminder_service = reminder_service
        self.presence_provider = presence_provider
        self.quiet_hours_provider = quiet_hours_provider
        self.busy_provider = busy_provider if callable(busy_provider) else None
        self._quiet_hours_active = False
        self.interval_seconds = float(interval_seconds)
        self.batch_size = batch_size
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._last_result = None

    def start(self):
        """Start the scheduler worker if it is not already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"success": True, "message": "Reminder scheduler is already running."}
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="MistyCareReminderScheduler",
                daemon=True,
            )
            self._thread.start()
        self.logger.info("Reminder scheduler started.")
        return {"success": True, "message": "Reminder scheduler started."}

    def stop(self, timeout=5):
        """Request shutdown and wait a bounded time for the worker."""
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout < 0:
            return {"success": False, "error": "timeout must be a non-negative number."}
        with self._lock:
            thread = self._thread
            if thread is None or not thread.is_alive():
                return {"success": True, "message": "Reminder scheduler is already stopped."}
            self._stop_event.set()
        thread.join(timeout=timeout)
        if thread.is_alive():
            return {"success": False, "error": "Reminder scheduler did not stop before the timeout."}
        self.logger.info("Reminder scheduler stopped.")
        return {"success": True, "message": "Reminder scheduler stopped."}

    def _run(self):
        while not self._stop_event.is_set():
            try:
                presence_available = False
                if self.presence_provider is not None:
                    try:
                        presence_available = self.presence_provider() is True
                    except Exception:
                        handle_error(
                            "ReminderScheduler.Presence",
                            RuntimeError("Presence provider failed; presence remains unknown.")
                        )
                quiet_hours_active = False
                if self.quiet_hours_provider is not None:
                    try:
                        quiet_hours_active = self.quiet_hours_provider() is True
                    except Exception:
                        quiet_hours_active = True
                        handle_error(
                            "ReminderScheduler.QuietHours",
                            RuntimeError("Quiet-hours lookup failed; reminder delivery is deferred."),
                        )
                self._quiet_hours_active = quiet_hours_active
                delivery_options = {
                    "presence_available": presence_available,
                    "limit": self.batch_size,
                }
                if self.quiet_hours_provider is not None:
                    delivery_options["quiet_hours_active"] = quiet_hours_active
                if self.busy_provider is not None:
                    try:
                        delivery_options["busy"] = self.busy_provider() is True
                    except Exception:
                        delivery_options["busy"] = False
                self._last_result = self.reminder_service.deliver_due_reminders(**delivery_options)
                if not isinstance(self._last_result, dict) or self._last_result.get("success") is not True:
                    self.logger.warning("Reminder polling returned an unsuccessful result.")
            except Exception:
                handle_error(
                    "ReminderScheduler",
                    RuntimeError("Reminder polling iteration failed.")
                )
            self._stop_event.wait(self.interval_seconds)

    def get_status(self):
        thread = self._thread
        return {
            "module": "ReminderScheduler",
            "running": thread is not None and thread.is_alive(),
            "interval_seconds": self.interval_seconds,
            "batch_size": self.batch_size,
            "presence_provider_available": self.presence_provider is not None,
            "quiet_hours_provider_available": self.quiet_hours_provider is not None,
            "quiet_hours_active": self._quiet_hours_active,
            "last_result_success": (
                self._last_result.get("success")
                if isinstance(self._last_result, dict)
                else None
            ),
            "deferred_for_quiet_hours": (
                self._last_result.get("deferred_for_quiet_hours", 0)
                if isinstance(self._last_result, dict)
                else 0
            ),
            "deferred_for_presence": (
                self._last_result.get("deferred_for_presence", 0)
                if isinstance(self._last_result, dict)
                else 0
            ),
        }
