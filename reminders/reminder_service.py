"""Application service for persistent, user-configured reminders."""

from datetime import datetime, timedelta, timezone

from database.reminder_repository import ReminderRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class ReminderService:
    """Manage reminders and route due notifications through robot speech."""

    RECURRENCES = {"NONE", "DAILY", "WEEKLY"}
    KINDS = {"GENERAL", "MEDICATION"}
    ACKNOWLEDGEMENTS = {"ACKNOWLEDGED", "TAKEN", "SKIPPED", "UNCERTAIN"}
    MAX_MESSAGE_LENGTH = 4000
    MAX_BATCH_SIZE = 100

    def __init__(self, repository=None, speech_output=None, max_attempts=3, retry_delay_seconds=60,
                 notification_service=None, escalation_enabled=True,
                 escalation_repeat_minutes=10, max_escalations=2):
        self.logger = setup_logger("AIstyCARE.ReminderService")
        self.repository = repository or ReminderRepository()
        self.speech_output = speech_output
        self.notification_service = notification_service
        if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or max_attempts < 1:
            raise ValueError("max_attempts must be a positive integer.")
        if (
            not isinstance(retry_delay_seconds, (int, float))
            or isinstance(retry_delay_seconds, bool)
            or retry_delay_seconds < 0
        ):
            raise ValueError("retry_delay_seconds must be a non-negative number.")
        self.max_attempts = max_attempts
        self.retry_delay_seconds = float(retry_delay_seconds)
        configured = self.configure_escalation(
            escalation_enabled, escalation_repeat_minutes, max_escalations
        )
        if not configured["success"]:
            raise ValueError(configured["error"])

    # ==========================================
    # ESCALATION CONFIGURATION (5.3)
    # ==========================================

    def configure_escalation(self, enabled, repeat_minutes=10, max_escalations=2):
        """Repeat an unacknowledged reminder, with a stronger notice, up to a limit."""
        if not isinstance(enabled, bool):
            return {"success": False, "error": "enabled must be a boolean."}
        if not isinstance(repeat_minutes, int) or isinstance(repeat_minutes, bool) or not 1 <= repeat_minutes <= 240:
            return {"success": False, "error": "repeat_minutes must be an integer from 1 to 240."}
        if not isinstance(max_escalations, int) or isinstance(max_escalations, bool) or not 0 <= max_escalations <= 5:
            return {"success": False, "error": "max_escalations must be an integer from 0 to 5."}
        self.escalation_enabled = enabled
        self.escalation_repeat_minutes = repeat_minutes
        self.max_escalations = max_escalations
        return {"success": True, "escalation": self.get_escalation_settings()}

    def get_escalation_settings(self):
        return {
            "enabled": self.escalation_enabled,
            "repeat_minutes": self.escalation_repeat_minutes,
            "max_escalations": self.max_escalations,
        }

    @staticmethod
    def _utc_datetime(value, field_name="scheduled_at"):
        if not isinstance(value, datetime):
            raise ValueError(f"{field_name} must be a datetime with a timezone.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must include a timezone.")
        return value.astimezone(timezone.utc)

    @staticmethod
    def _validate_id(reminder_id):
        if not isinstance(reminder_id, int) or isinstance(reminder_id, bool) or reminder_id < 1:
            raise ValueError("Reminder ID must be a positive integer.")

    @staticmethod
    def _validate_priority(priority):
        if not isinstance(priority, int) or isinstance(priority, bool) or not 1 <= priority <= 5:
            raise ValueError("Priority must be an integer from 1 (highest) to 5 (lowest).")

    def create_reminder(
        self,
        title,
        message,
        scheduled_at,
        recurrence="NONE",
        kind="GENERAL",
        priority=3,
        requires_presence=False,
    ):
        try:
            title = self._validate_text(title, "title", 200)
            message = self._validate_text(message, "message", self.MAX_MESSAGE_LENGTH)
            scheduled_at = self._utc_datetime(scheduled_at)
            recurrence = self._choice(recurrence, self.RECURRENCES, "recurrence")
            kind = self._choice(kind, self.KINDS, "kind")
            self._validate_priority(priority)
            if not isinstance(requires_presence, bool):
                raise ValueError("requires_presence must be a boolean.")
            reminder = self.repository.create({
                "title": title,
                "message": message,
                "scheduled_at": scheduled_at,
                "recurrence": recurrence,
                "kind": kind,
                "priority": priority,
                "requires_presence": requires_presence,
                "status": "ACTIVE",
                "delivery_status": "PENDING",
                "delivery_attempts": 0,
            })
            self.logger.info("Reminder created. ID: %s; type: %s.", reminder["id"], kind)
            return {"success": True, "reminder": reminder}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def get_reminder(self, reminder_id):
        try:
            self._validate_id(reminder_id)
            reminder = self.repository.get(reminder_id)
            if reminder is None:
                return {"success": False, "error": "Reminder was not found."}
            return {"success": True, "reminder": reminder}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def list_reminders(self, limit=100, status=None):
        try:
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_BATCH_SIZE:
                raise ValueError("limit must be an integer from 1 to 100.")
            if status is not None:
                status = self._choice(status, {"ACTIVE", "COMPLETED", "CANCELLED"}, "status")
            return {"success": True, "reminders": self.repository.list(limit, status)}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "reminders": [], "error": str(exc)}

    def update_reminder(self, reminder_id, **changes):
        try:
            self._validate_id(reminder_id)
            allowed = {"title", "message", "scheduled_at", "recurrence", "kind", "priority", "requires_presence"}
            if not changes or set(changes) - allowed:
                raise ValueError("Provide one or more supported reminder fields to update.")
            if "title" in changes:
                changes["title"] = self._validate_text(changes["title"], "title", 200)
            if "message" in changes:
                changes["message"] = self._validate_text(changes["message"], "message", self.MAX_MESSAGE_LENGTH)
            if "scheduled_at" in changes:
                changes["scheduled_at"] = self._utc_datetime(changes["scheduled_at"])
            if "recurrence" in changes:
                changes["recurrence"] = self._choice(changes["recurrence"], self.RECURRENCES, "recurrence")
            if "kind" in changes:
                changes["kind"] = self._choice(changes["kind"], self.KINDS, "kind")
            if "priority" in changes:
                self._validate_priority(changes["priority"])
            if "requires_presence" in changes and not isinstance(changes["requires_presence"], bool):
                raise ValueError("requires_presence must be a boolean.")
            reminder = self.repository.update(reminder_id, changes)
            if reminder is None:
                return {"success": False, "error": "Active reminder was not found."}
            return {"success": True, "reminder": reminder}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def get_due_reminders(self, now=None, presence_available=False, limit=100):
        try:
            now = self._utc_datetime(now, "now") if now is not None else datetime.now(timezone.utc)
            if not isinstance(presence_available, bool):
                raise ValueError("presence_available must be a boolean.")
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_BATCH_SIZE:
                raise ValueError("limit must be an integer from 1 to 100.")
            reminders = self.repository.get_due(now, limit, presence_available)
            return {"success": True, "due_reminders": reminders, "count": len(reminders)}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "due_reminders": [], "error": str(exc)}

    def deliver_due_reminders(self, now=None, presence_available=False, limit=100, quiet_hours_active=False,
                              busy=False):
        """Claim due reminders and attempt robot speech; callers schedule polling.

        Context-aware timing (5.4): during quiet hours nothing is delivered; while
        the user is busy (mid-conversation or robot speaking) only priority-1
        reminders are delivered and the rest wait for the next poll.
        """
        if self.speech_output is None:
            return {"success": False, "error": "Speech output service is unavailable."}
        try:
            now = self._utc_datetime(now, "now") if now is not None else datetime.now(timezone.utc)
            if not isinstance(presence_available, bool):
                raise ValueError("presence_available must be a boolean.")
            if not isinstance(quiet_hours_active, bool):
                raise ValueError("quiet_hours_active must be a boolean.")
            if not isinstance(busy, bool):
                raise ValueError("busy must be a boolean.")
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_BATCH_SIZE:
                raise ValueError("limit must be an integer from 1 to 100.")

            missed = self.repository.roll_forward_missed(now)
            for reminder_id in missed:
                if self.notification_service is not None:
                    self._clear_visual_notice(reminder_id, "MISSED")
            max_priority = 1 if busy else None
            all_due = self.repository.get_due(now, limit, presence_available=True)
            deferred_busy = 0
            if busy:
                deferred_busy = sum(1 for reminder in all_due if reminder["priority"] > 1)
            deferred_count = sum(
                1 for reminder in all_due
                if reminder["requires_presence"] and not presence_available
            )
            claimed = (
                [] if quiet_hours_active
                else self.repository.claim_due(now, limit, presence_available, max_priority=max_priority)
            )
            outcomes = []
            for reminder in claimed:
                try:
                    speech_result = self.speech_output.speak(reminder["message"])
                    delivered = isinstance(speech_result, dict) and speech_result.get("success") is True
                except Exception:
                    delivered = False
                visual_result = None
                if delivered and self.notification_service is not None:
                    try:
                        visual_result = self.notification_service.notify(
                            reminder["id"], reminder["priority"]
                        )
                        self.repository.record_event(
                            reminder["id"],
                            "VISUAL_NOTICE_DISPATCHED" if visual_result.get("success") else "VISUAL_NOTICE_FAILED",
                            "LED_AND_EXPRESSION",
                        )
                    except Exception:
                        visual_result = {"success": False, "error": "Visual notification failed."}
                        try:
                            self.repository.record_event(reminder["id"], "VISUAL_NOTICE_FAILED", "LED_AND_EXPRESSION")
                        except Exception:
                            handle_error("ReminderService.Notification", RuntimeError("Visual notification event could not be saved."))
                retry_at = None
                if not delivered and reminder["delivery_attempts"] < self.max_attempts:
                    delay = min(
                        self.retry_delay_seconds * (2 ** (reminder["delivery_attempts"] - 1)),
                        3600,
                    )
                    retry_at = now + timedelta(seconds=delay)
                updated = self.repository.record_delivery(
                    reminder["id"],
                    succeeded=delivered,
                    now=now,
                    retry_at=retry_at,
                    max_attempts=self.max_attempts,
                )
                outcomes.append({
                    "reminder_id": reminder["id"],
                    "success": delivered,
                    "delivery_status": updated["delivery_status"] if updated else "UNKNOWN",
                    "attempt": reminder["delivery_attempts"],
                    "visual_notification": (
                        visual_result.get("success") is True if visual_result is not None else False
                    ),
                })
            escalations = []
            if not quiet_hours_active:
                escalations = self._escalate(now, max_priority)
            return {
                "success": True,
                "claimed_count": len(claimed),
                "deferred_for_presence": deferred_count,
                "deferred_for_quiet_hours": len(all_due) if quiet_hours_active else 0,
                "deferred_while_busy": deferred_busy,
                "missed_rolled_forward": len(missed),
                "escalations": escalations,
                "outcomes": outcomes,
            }
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": "Due reminders could not be delivered."}

    def _escalate(self, now, max_priority=None):
        """Re-notify unacknowledged reminders with an escalated notice (5.3)."""
        if not self.escalation_enabled or self.max_escalations == 0:
            return []
        candidates = self.repository.escalation_candidates(
            now,
            repeat_after=timedelta(minutes=self.escalation_repeat_minutes),
            max_escalations=self.max_escalations,
            max_priority=max_priority,
        )
        results = []
        for reminder in candidates:
            level = reminder["escalation_level"]
            try:
                speech = self.speech_output.speak("Reminder again: " + reminder["message"])
                spoken = isinstance(speech, dict) and speech.get("success") is True
            except Exception:
                spoken = False
            visual = False
            if self.notification_service is not None:
                try:
                    escalated_priority = max(1, reminder["priority"] - level)
                    visual = self.notification_service.notify(reminder["id"], escalated_priority).get("success") is True
                except Exception:
                    visual = False
            self.repository.record_event(
                reminder["id"], "ESCALATED" if spoken else "ESCALATION_FAILED", f"LEVEL_{level}"
            )
            if spoken:
                self.repository.mark_notice(reminder["id"], now)
            results.append({"reminder_id": reminder["id"], "level": level,
                            "spoken": spoken, "visual_notification": visual})
        return results

    def get_adherence_summary(self, days=30, now=None):
        """User-reported medication adherence history (5.6).

        Counts only what the user reported (TAKEN / SKIPPED / UNCERTAIN /
        ACKNOWLEDGED) plus reminders that passed unacknowledged (MISSED).
        Nothing here infers that a medication was or was not actually taken.
        """
        try:
            if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 366:
                raise ValueError("days must be an integer from 1 to 366.")
            now = self._utc_datetime(now, "now") if now is not None else datetime.now(timezone.utc)
            since = now - timedelta(days=days)
            rows = self.repository.medication_acknowledgements(since)
            per_reminder = {}
            totals = {"TAKEN": 0, "SKIPPED": 0, "UNCERTAIN": 0, "ACKNOWLEDGED": 0, "MISSED": 0, "SNOOZED": 0}
            for row in rows:
                outcome = row["details"] if row["event_type"] == "ACKNOWLEDGED" else row["event_type"]
                if outcome not in totals:
                    continue
                entry = per_reminder.setdefault(row["reminder_id"], {
                    "reminder_id": row["reminder_id"], "title": row["title"],
                    **{key: 0 for key in totals},
                })
                entry[outcome] += 1
                totals[outcome] += 1
            reported = totals["TAKEN"] + totals["SKIPPED"] + totals["UNCERTAIN"]
            return {
                "success": True,
                "days": days,
                "totals": totals,
                "user_reported_taken_rate": round(totals["TAKEN"] / (reported + totals["MISSED"]), 3)
                if reported + totals["MISSED"] else None,
                "reminders": sorted(per_reminder.values(), key=lambda item: item["reminder_id"]),
                "note": "Based only on user-reported acknowledgements; AIstyCARE does not verify medication intake.",
            }
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def acknowledge_reminder(
        self,
        reminder_id,
        acknowledgement="ACKNOWLEDGED",
        now=None,
        speak_follow_up=False,
    ):
        try:
            self._validate_id(reminder_id)
            if not isinstance(speak_follow_up, bool):
                raise ValueError("speak_follow_up must be a boolean.")
            acknowledgement = self._choice(
                acknowledgement,
                self.ACKNOWLEDGEMENTS,
                "acknowledgement",
            )
            reminder_result = self.get_reminder(reminder_id)
            if not reminder_result.get("success"):
                return reminder_result
            reminder = reminder_result["reminder"]
            if acknowledgement == "TAKEN" and reminder["kind"] != "MEDICATION":
                raise ValueError("TAKEN acknowledgement is only valid for medication reminders.")
            now = self._utc_datetime(now, "now") if now is not None else datetime.now(timezone.utc)
            next_schedule = self._next_occurrence(reminder, now) if reminder["recurrence"] != "NONE" else None
            updated = self.repository.acknowledge(
                reminder_id,
                acknowledgement,
                now,
                next_schedule,
            )
            if updated is None:
                return {"success": False, "error": "Reminder must be active and dispatched before acknowledgement."}
            self._clear_visual_notice(reminder_id, "USER_ACKNOWLEDGED")
            result = {
                "success": True,
                "reminder": updated,
                "user_reported_acknowledgement": acknowledgement,
            }
            if speak_follow_up:
                if self.speech_output is None:
                    result["follow_up"] = {
                        "success": False,
                        "error": "Speech output service is unavailable.",
                    }
                else:
                    # This is a neutral, user-requested offer. It never asserts
                    # that a medication was taken or that a task was completed.
                    result["follow_up"] = self.speech_output.speak(
                        "Would you like help with anything else?"
                    )
            return result
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def snooze_reminder(self, reminder_id, minutes=10, now=None):
        try:
            self._validate_id(reminder_id)
            if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 1440:
                raise ValueError("minutes must be an integer from 1 to 1440.")
            now = self._utc_datetime(now, "now") if now is not None else datetime.now(timezone.utc)
            updated = self.repository.snooze(reminder_id, now + timedelta(minutes=minutes), now)
            if updated is None:
                return {"success": False, "error": "Active reminder was not found."}
            self._clear_visual_notice(reminder_id, "SNOOZED")
            return {"success": True, "reminder": updated}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def cancel_reminder(self, reminder_id):
        try:
            self._validate_id(reminder_id)
            if not self.repository.cancel(reminder_id):
                return {"success": False, "error": "Active reminder was not found."}
            self._clear_visual_notice(reminder_id, "CANCELLED")
            return {"success": True, "reminder_id": reminder_id, "status": "CANCELLED"}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def delete_reminder(self, reminder_id):
        try:
            self._validate_id(reminder_id)
            if not self.repository.delete(reminder_id):
                return {"success": False, "error": "Reminder was not found."}
            if self.notification_service is not None:
                self.notification_service.clear(reminder_id)
            return {"success": True, "reminder_id": reminder_id, "deleted": True}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "error": str(exc)}

    def _clear_visual_notice(self, reminder_id, reason):
        if self.notification_service is None:
            return
        try:
            self.notification_service.clear(reminder_id)
            self.repository.record_event(reminder_id, "VISUAL_NOTICE_CLEARED", reason)
        except Exception:
            handle_error(
                "ReminderService.Notification",
                RuntimeError("Visual notification cleanup failed."),
            )

    def get_reminder_events(self, reminder_id):
        try:
            self._validate_id(reminder_id)
            events = self.repository.events(reminder_id)
            if events is None:
                return {"success": False, "error": "Reminder was not found."}
            return {"success": True, "events": events}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "events": [], "error": str(exc)}

    def list_recent_events(self, limit=100):
        try:
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
                raise ValueError("limit must be an integer from 1 to 500.")
            return {"success": True, "events": self.repository.recent_events(limit)}
        except Exception as exc:
            handle_error("ReminderService", exc)
            return {"success": False, "events": [], "error": str(exc)}

    @staticmethod
    def _validate_text(value, name, max_length):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
            raise ValueError(f"{name} must be non-empty text of at most {max_length} characters.")
        return value.strip()

    @staticmethod
    def _choice(value, choices, name):
        if not isinstance(value, str):
            raise ValueError(f"{name} must be one of: {', '.join(sorted(choices))}.")
        normalized = value.strip().upper()
        if normalized not in choices:
            raise ValueError(f"{name} must be one of: {', '.join(sorted(choices))}.")
        return normalized

    @staticmethod
    def _next_occurrence(reminder, now):
        scheduled_at = reminder["scheduled_at"]
        if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
            scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
        else:
            scheduled_at = scheduled_at.astimezone(timezone.utc)
        interval = timedelta(days=1 if reminder["recurrence"] == "DAILY" else 7)
        if scheduled_at > now:
            return scheduled_at + interval
        intervals = int((now - scheduled_at).total_seconds() // interval.total_seconds()) + 1
        return scheduled_at + interval * intervals

    def get_status(self):
        return {
            "module": "ReminderService",
            "repository_available": self.repository is not None,
            "speech_output_available": self.speech_output is not None,
            "notification_service_available": self.notification_service is not None,
            "max_attempts": self.max_attempts,
            "escalation": self.get_escalation_settings(),
        }
