# ==========================================
# MISTYCARE - DATA RETENTION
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

from datetime import datetime, timedelta, timezone

from sqlalchemy import func

from database.schema import (
    Conversation,
    ConversationMessage,
    DataManagementAudit,
    Reminder,
    ReminderEvent,
    SafetyEvent,
)
from database.session_manager import transactional_session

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

    @staticmethod
    def _audit(session, action, entity_type, count):
        # entity_id carries the number of records removed (no identifiers or content).
        session.add(DataManagementAudit(action=action, entity_type=entity_type,
                                        entity_id=count, actor="RETENTION_POLICY"))
