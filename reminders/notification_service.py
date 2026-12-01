"""Simulation-only visual reminder notifications through the robot abstraction."""

from threading import RLock

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class ReminderNotificationService:
    """Show a bounded priority color/expression without affecting speech status."""

    COLORS_BY_PRIORITY = {
        1: (220, 40, 48),
        2: (235, 126, 34),
        3: (35, 132, 184),
        4: (55, 155, 118),
        5: (75, 145, 112),
    }

    def __init__(self, robot=None, mode="SIMULATION"):
        self.logger = setup_logger("MistyCare.ReminderNotifications")
        self.robot = robot
        self.mode = str(mode).strip().upper()
        self._lock = RLock()
        self._active = {}

    def notify(self, reminder_id, priority):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Visual reminder notifications are restricted to simulation mode."}
        if not isinstance(reminder_id, int) or isinstance(reminder_id, bool) or reminder_id < 1:
            return {"success": False, "error": "Reminder ID must be a positive integer."}
        if not isinstance(priority, int) or isinstance(priority, bool) or priority not in self.COLORS_BY_PRIORITY:
            return {"success": False, "error": "Reminder priority is unsupported."}
        if self.robot is None:
            return {"success": False, "error": "Robot visual interface is unavailable."}

        try:
            with self._lock:
                self._active[reminder_id] = priority
                success, channel_errors, led_ok, expression_ok = self._render_highest_priority()
            self.logger.info("Simulated visual reminder notification processed for reminder ID %s.", reminder_id)
            return {
                "success": success,
                "channels": {"led": led_ok, "expression": expression_ok},
                "error": "Visual notification could not be fully applied." if channel_errors else None,
            }
        except Exception:
            with self._lock:
                self._active.pop(reminder_id, None)
            handle_error("ReminderNotifications", RuntimeError("Visual reminder notification failed."))
            return {"success": False, "error": "Visual reminder notification failed."}

    def clear(self, reminder_id):
        if not isinstance(reminder_id, int) or isinstance(reminder_id, bool) or reminder_id < 1:
            return {"success": False, "error": "Reminder ID must be a positive integer."}
        try:
            with self._lock:
                existed = self._active.pop(reminder_id, None) is not None
                success, channel_errors, led_ok, expression_ok = self._render_highest_priority()
            return {
                "success": success,
                "cleared": existed,
                "channels": {"led": led_ok, "expression": expression_ok},
                "error": "Visual notification could not be reset." if channel_errors else None,
            }
        except Exception:
            handle_error("ReminderNotifications", RuntimeError("Visual reminder notification could not be cleared."))
            return {"success": False, "cleared": False, "error": "Visual reminder notification could not be cleared."}

    def _render_highest_priority(self):
        if self.robot is None:
            return False, True, False, False
        if self._active:
            priority = min(self._active.values())
            color = self.COLORS_BY_PRIORITY[priority]
            expression = "CURIOUS"
        else:
            color = (0, 0, 0)
            expression = "NEUTRAL"
        led_ok = getattr(self.robot, "set_led", lambda *_: False)(*color) is True
        expression_ok = getattr(self.robot, "set_expression", lambda *_: False)(expression) is True
        return led_ok and expression_ok, not (led_ok and expression_ok), led_ok, expression_ok

    def get_status(self):
        with self._lock:
            return {
                "module": "ReminderNotificationService",
                "mode": self.mode,
                "available": self.robot is not None,
                "active_visual_notifications": len(self._active),
                "notification_channels": ["LED", "EXPRESSION"],
                "simulation_only": True,
            }

    def shutdown(self):
        """Clear transient visual cues before the app disconnects its robot."""
        if self.mode != "SIMULATION":
            return {"success": True, "message": "No simulation visual state to reset."}
        try:
            with self._lock:
                self._active.clear()
                success, _, _, _ = self._render_highest_priority()
            return {
                "success": success,
                "message": "Visual state reset." if success else "Visual state could not be fully reset.",
            }
        except Exception:
            handle_error("ReminderNotifications", RuntimeError("Visual state shutdown reset failed."))
            return {"success": False, "error": "Visual state could not be reset."}
