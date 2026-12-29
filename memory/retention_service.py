# ==========================================
# AISTYCARE - DATA RETENTION
# Roadmap 12.1 / 12.6
# ==========================================

"""On-demand data retention: remove old personal data by explicit policy.

Nothing runs automatically. The owner chooses how many days to keep and can
preview the effect with ``dry_run=True`` first. Only these are covered:

- conversations (and their messages) with no activity for N days,
- safety events that were CLOSED or DISMISSED more than N days ago
  (open events are never deleted),
- reminder lifecycle events older than N days for reminders that are no
  longer active.

Every applied run writes one metadata-only audit record per category.
"""

import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func

from database.schema import (
    CareEntry,
    CareNote,
    Conversation,
    ConversationMessage,
    DataManagementAudit,
    DiagnosticEvent,
    MemoryEntry,
    Reminder,
    ReminderEvent,
    SafetyEvent,
)
from database.session_manager import transactional_session
from monitoring.error_handler import handle_error

MIN_DAYS = 7
MAX_DAYS = 3650


class DataRetentionService:

    def apply(self, conversation_days=None, closed_safety_event_days=None,
              reminder_event_days=None, dry_run=True, now=None):
        for name, value in (("conversation_days", conversation_days),
                            ("closed_safety_event_days", closed_safety_event_days),
                            ("reminder_event_days", reminder_event_days)):
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)
                                      or not MIN_DAYS <= value <= MAX_DAYS):
                return {"success": False, "error": f"{name} must be an integer from {MIN_DAYS} to {MAX_DAYS}."}
        if not isinstance(dry_run, bool):
            return {"success": False, "error": "dry_run must be a boolean."}
        if conversation_days is None and closed_safety_event_days is None and reminder_event_days is None:
            return {"success": False, "error": "Provide at least one retention period."}
        now = now or datetime.now(timezone.utc)
        result = {"conversations": 0, "messages": 0, "closed_safety_events": 0, "reminder_events": 0}

        with transactional_session() as session:
            if conversation_days is not None:
                cutoff = now - timedelta(days=conversation_days)
                last_activity = session.query(
                    ConversationMessage.conversation_id, func.max(ConversationMessage.created_at)
                ).group_by(ConversationMessage.conversation_id).subquery()
                rows = session.query(Conversation).outerjoin(
                    last_activity, last_activity.c.conversation_id == Conversation.id
                ).filter(
                    func.coalesce(last_activity.c[1], Conversation.created_at) < cutoff
                ).all()
                result["conversations"] = len(rows)
                result["messages"] = session.query(ConversationMessage).filter(
                    ConversationMessage.conversation_id.in_([row.id for row in rows])
                ).count() if rows else 0
                if not dry_run:
                    for row in rows:
                        session.delete(row)
                    self._audit(session, "RETENTION_DELETE", "SESSION", len(rows))

            if closed_safety_event_days is not None:
                cutoff = now - timedelta(days=closed_safety_event_days)
                rows = session.query(SafetyEvent).filter(
                    SafetyEvent.status.in_(("CLOSED", "DISMISSED")),
                    SafetyEvent.updated_at < cutoff,
                ).all()
                result["closed_safety_events"] = len(rows)
                if not dry_run:
                    for row in rows:
                        session.delete(row)
                    self._audit(session, "RETENTION_DELETE", "SAFETY_EVENT", len(rows))

            if reminder_event_days is not None:
                cutoff = now - timedelta(days=reminder_event_days)
                query = session.query(ReminderEvent).join(
                    Reminder, Reminder.id == ReminderEvent.reminder_id
                ).filter(Reminder.status != "ACTIVE", ReminderEvent.created_at < cutoff)
                ids = [row.id for row in query.all()]
                result["reminder_events"] = len(ids)
                if not dry_run and ids:
                    session.query(ReminderEvent).filter(ReminderEvent.id.in_(ids)).delete(
                        synchronize_session=False)
                    self._audit(session, "RETENTION_DELETE", "REMINDER_EVENT", len(ids))
            session.flush()

        return {"success": True, "dry_run": dry_run, "would_delete" if dry_run else "deleted": result}

    # ------------------------------------------------------------------
    # Owner's standard policy (decided 2026-12-01)
    # ------------------------------------------------------------------
    #   IMPORTANT  (kept 6 months): saved memories the user still uses,
    #       medication reminders and their history, closed safety events.
    #   EVERYDAY   (kept 1 month): chat history, switched-off memories,
    #       finished general reminders and their history, diagnostics.
    IMPORTANT_DAYS = 180
    EVERYDAY_DAYS = 30

    def apply_standard_policy(self, important_days=None, everyday_days=None, dry_run=True, now=None):
        important_days = self.IMPORTANT_DAYS if important_days is None else important_days
        everyday_days = self.EVERYDAY_DAYS if everyday_days is None else everyday_days
        for name, value in (("important_days", important_days), ("everyday_days", everyday_days)):
            if not isinstance(value, int) or isinstance(value, bool) or not MIN_DAYS <= value <= MAX_DAYS:
                return {"success": False, "error": f"{name} must be an integer from {MIN_DAYS} to {MAX_DAYS}."}
        if everyday_days > important_days:
            return {"success": False, "error": "everyday_days cannot be longer than important_days."}
        if not isinstance(dry_run, bool):
            return {"success": False, "error": "dry_run must be a boolean."}
        now = now or datetime.now(timezone.utc)
        important_cutoff = now - timedelta(days=important_days)
        everyday_cutoff = now - timedelta(days=everyday_days)

        base = self.apply(conversation_days=everyday_days, closed_safety_event_days=important_days,
                          dry_run=dry_run, now=now)
        if not base.get("success"):
            return base
        counts = dict(base["would_delete" if dry_run else "deleted"])
        counts.pop("reminder_events", None)

        with transactional_session() as session:
            groups = {
                "important_memories": session.query(MemoryEntry).filter(
                    MemoryEntry.is_active.is_(True), MemoryEntry.updated_at < important_cutoff),
                "everyday_memories": session.query(MemoryEntry).filter(
                    MemoryEntry.is_active.is_(False), MemoryEntry.updated_at < everyday_cutoff),
                "finished_medication_reminders": session.query(Reminder).filter(
                    Reminder.kind == "MEDICATION", Reminder.status != "ACTIVE",
                    Reminder.updated_at < important_cutoff),
                "finished_general_reminders": session.query(Reminder).filter(
                    Reminder.kind != "MEDICATION", Reminder.status != "ACTIVE",
                    Reminder.updated_at < everyday_cutoff),
            }
            for key, query in groups.items():
                rows = query.all()
                counts[key] = len(rows)
                if not dry_run and rows:
                    for row in rows:
                        session.delete(row)  # reminder events cascade
                    entity = "MEMORY" if "memor" in key else "REMINDER"
                    self._audit(session, "RETENTION_DELETE", entity, len(rows))

            # History of reminders that are still active: medication kept longer.
            for key, kind_filter, cutoff in (
                ("medication_reminder_history", Reminder.kind == "MEDICATION", important_cutoff),
                ("general_reminder_history", Reminder.kind != "MEDICATION", everyday_cutoff),
            ):
                ids = [row.id for row in session.query(ReminderEvent).join(
                    Reminder, Reminder.id == ReminderEvent.reminder_id
                ).filter(kind_filter, Reminder.status == "ACTIVE", ReminderEvent.created_at < cutoff).all()]
                counts[key] = len(ids)
                if not dry_run and ids:
                    session.query(ReminderEvent).filter(ReminderEvent.id.in_(ids)).delete(synchronize_session=False)
                    self._audit(session, "RETENTION_DELETE", "REMINDER_EVENT", len(ids))

            # Homecare (2026-12-30): health records are important, finished list items and messages everyday.
            for key, query in (
                ("care_records", session.query(CareEntry).filter(CareEntry.occurred_at < important_cutoff)),
                ("finished_care_notes", session.query(CareNote).filter(
                    CareNote.status != "OPEN", CareNote.updated_at < everyday_cutoff)),
            ):
                counts[key] = query.count()
                if not dry_run and counts[key]:
                    query.delete(synchronize_session=False)
                    self._audit(session, "RETENTION_DELETE", "CARE", counts[key])

            diagnostics = session.query(DiagnosticEvent).filter(
                DiagnosticEvent.occurred_at < everyday_cutoff.astimezone(timezone.utc).isoformat())
            counts["diagnostic_events"] = diagnostics.count()
            if not dry_run and counts["diagnostic_events"]:
                diagnostics.delete(synchronize_session=False)
                self._audit(session, "RETENTION_DELETE", "DIAGNOSTIC_EVENT", counts["diagnostic_events"])
            session.flush()

        return {"success": True, "dry_run": dry_run, "important_days": important_days,
                "everyday_days": everyday_days, "would_delete" if dry_run else "deleted": counts}

    @staticmethod
    def _audit(session, action, entity_type, count):
        # entity_id carries the number of records removed (no identifiers or content).
        session.add(DataManagementAudit(action=action, entity_type=entity_type,
                                        entity_id=count, actor="RETENTION_POLICY"))


class RetentionScheduler:
    """Run the standard retention policy once a day in the background."""

    def __init__(self, service=None, important_days=180, everyday_days=30,
                 interval_seconds=86400, first_run_delay_seconds=600):
        self.service = service or DataRetentionService()
        self.important_days = important_days
        self.everyday_days = everyday_days
        self.interval_seconds = interval_seconds
        self.first_run_delay_seconds = first_run_delay_seconds
        self._stop = threading.Event()
        self._thread = None
        self.last_result = None
        self.last_run_at = None

    def run_once(self):
        self.last_result = self.service.apply_standard_policy(
            self.important_days, self.everyday_days, dry_run=False)
        self.last_run_at = datetime.now(timezone.utc).isoformat()
        return self.last_result

    def _run(self):
        delay = self.first_run_delay_seconds
        while not self._stop.wait(delay):
            try:
                self.run_once()
            except Exception:
                handle_error("RetentionScheduler", RuntimeError("Retention run failed."))
            delay = self.interval_seconds

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return {"success": True, "message": "Retention scheduler is already running."}
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="MistyCareRetention", daemon=True)
        self._thread.start()
        return {"success": True, "message": "Retention scheduler started."}

    def stop(self, timeout=5):
        if self._thread is None or not self._thread.is_alive():
            return {"success": True, "message": "Retention scheduler is already stopped."}
        self._stop.set()
        self._thread.join(timeout=timeout)
        return {"success": not self._thread.is_alive()}

    def get_status(self):
        return {
            "module": "RetentionScheduler",
            "running": self._thread is not None and self._thread.is_alive(),
            "important_days": self.important_days,
            "everyday_days": self.everyday_days,
            "interval_seconds": self.interval_seconds,
            "last_run_at": self.last_run_at,
            "last_result": self.last_result,
        }
