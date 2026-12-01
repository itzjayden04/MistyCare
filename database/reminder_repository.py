"""Transactional repository operations for reminders and their audit events."""

from datetime import timedelta, timezone

from sqlalchemy import func, or_

from database.schema import Reminder, ReminderEvent
from database.session_manager import transactional_session


class ReminderRepository:
    """Persist reminder state and append-only lifecycle events."""

    @staticmethod
    def _serialize(reminder):
        return {
            "id": reminder.id,
            "title": reminder.title,
            "message": reminder.message,
            "scheduled_at": reminder.scheduled_at,
            "recurrence": reminder.recurrence,
            "kind": reminder.kind,
            "priority": reminder.priority,
            "requires_presence": reminder.requires_presence,
            "status": reminder.status,
            "delivery_status": reminder.delivery_status,
            "delivery_attempts": reminder.delivery_attempts,
            "next_attempt_at": reminder.next_attempt_at,
            "last_dispatched_at": reminder.last_dispatched_at,
            "latest_acknowledgement": reminder.latest_acknowledgement,
            "acknowledged_at": reminder.acknowledged_at,
            "created_at": reminder.created_at,
            "updated_at": reminder.updated_at,
        }

    @staticmethod
    def _event(session, reminder_id, event_type, details=None):
        session.add(ReminderEvent(
            reminder_id=reminder_id,
            event_type=event_type,
            details=details,
        ))

    def create(self, values):
        with transactional_session() as session:
            reminder = Reminder(**values)
            session.add(reminder)
            session.flush()
            self._event(session, reminder.id, "CREATED")
            return self._serialize(reminder)

    def get(self, reminder_id):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            return self._serialize(reminder) if reminder else None

    def list(self, limit=100, status=None):
        with transactional_session() as session:
            query = session.query(Reminder).order_by(Reminder.scheduled_at.asc(), Reminder.id.asc())
            if status is not None:
                query = query.filter(Reminder.status == status)
            return [self._serialize(item) for item in query.limit(limit).all()]

    def update(self, reminder_id, values):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None or reminder.status != "ACTIVE":
                return None
            schedule_changed = "scheduled_at" in values or "recurrence" in values
            for name, value in values.items():
                setattr(reminder, name, value)
            if schedule_changed:
                reminder.delivery_status = "PENDING"
                reminder.delivery_attempts = 0
                reminder.next_attempt_at = None
                reminder.last_dispatched_at = None
                reminder.latest_acknowledgement = None
                reminder.acknowledged_at = None
            self._event(session, reminder_id, "UPDATED")
            session.flush()
            return self._serialize(reminder)

    def get_due(self, now, limit=100, presence_available=False, max_priority=None):
        with transactional_session() as session:
            query = session.query(Reminder).filter(
                Reminder.status == "ACTIVE",
                Reminder.delivery_status.in_(("PENDING", "RETRY")),
                Reminder.scheduled_at <= now,
                or_(Reminder.next_attempt_at.is_(None), Reminder.next_attempt_at <= now),
            )
            if max_priority is not None:
                query = query.filter(Reminder.priority <= max_priority)
            if not presence_available:
                query = query.filter(Reminder.requires_presence.is_(False))
            reminders = query.order_by(
                Reminder.priority.asc(), Reminder.scheduled_at.asc(), Reminder.id.asc()
            ).limit(limit).all()
            return [self._serialize(item) for item in reminders]

    def claim_due(self, now, limit=100, presence_available=False, max_priority=None):
        """Atomically mark due reminders as delivering to reduce duplicate sends."""
        with transactional_session() as session:
            query = session.query(Reminder).filter(
                Reminder.status == "ACTIVE",
                Reminder.delivery_status.in_(("PENDING", "RETRY")),
                Reminder.scheduled_at <= now,
                or_(Reminder.next_attempt_at.is_(None), Reminder.next_attempt_at <= now),
            )
            if max_priority is not None:
                query = query.filter(Reminder.priority <= max_priority)
            if not presence_available:
                query = query.filter(Reminder.requires_presence.is_(False))
            reminders = query.order_by(
                Reminder.priority.asc(), Reminder.scheduled_at.asc(), Reminder.id.asc()
            ).limit(limit).all()
            result = []
            for reminder in reminders:
                reminder.delivery_status = "DELIVERING"
                reminder.delivery_attempts += 1
                reminder.next_attempt_at = None
                self._event(session, reminder.id, "DELIVERY_STARTED")
                result.append(self._serialize(reminder))
            session.flush()
            return result

    def record_delivery(self, reminder_id, succeeded, now, retry_at=None, max_attempts=3):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None or reminder.status != "ACTIVE":
                return None
            if succeeded:
                reminder.delivery_status = "DISPATCHED"
                reminder.last_dispatched_at = now
                reminder.next_attempt_at = None
                self._event(session, reminder_id, "DISPATCHED")
            else:
                if reminder.delivery_attempts >= max_attempts:
                    reminder.delivery_status = "FAILED"
                    reminder.next_attempt_at = None
                    event_type = "DELIVERY_FAILED"
                else:
                    reminder.delivery_status = "RETRY"
                    reminder.next_attempt_at = retry_at
                    event_type = "DELIVERY_RETRY_SCHEDULED"
                self._event(session, reminder_id, event_type)
            session.flush()
            return self._serialize(reminder)

    def record_event(self, reminder_id, event_type, details=None):
        with transactional_session() as session:
            if session.get(Reminder, reminder_id) is None:
                return False
            self._event(session, reminder_id, event_type, details)
            return True

    def acknowledge(self, reminder_id, acknowledgement, now, next_schedule=None):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if (
                reminder is None
                or reminder.status != "ACTIVE"
                or reminder.delivery_status != "DISPATCHED"
            ):
                return None
            reminder.latest_acknowledgement = acknowledgement
            reminder.acknowledged_at = now
            if reminder.recurrence == "NONE":
                reminder.status = "COMPLETED"
            else:
                reminder.scheduled_at = next_schedule
                reminder.delivery_status = "PENDING"
                reminder.delivery_attempts = 0
                reminder.last_dispatched_at = None
                reminder.next_attempt_at = None
            self._event(session, reminder_id, "ACKNOWLEDGED", acknowledgement)
            session.flush()
            return self._serialize(reminder)

    @staticmethod
    def _aware(value):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def roll_forward_missed(self, now):
        """Advance recurring reminders whose occurrence passed without acknowledgement.

        Without this, an unacknowledged (or failed) daily reminder would stay
        DISPATCHED/FAILED forever and never fire again. The missed occurrence is
        recorded as a MISSED event; nothing is inferred about the user.
        """
        rolled = []
        with transactional_session() as session:
            rows = session.query(Reminder).filter(
                Reminder.status == "ACTIVE",
                Reminder.recurrence.in_(("DAILY", "WEEKLY")),
                Reminder.delivery_status.in_(("DISPATCHED", "FAILED")),
            ).all()
            for reminder in rows:
                interval = timedelta(days=1 if reminder.recurrence == "DAILY" else 7)
                scheduled = self._aware(reminder.scheduled_at)
                if scheduled + interval > now:
                    continue
                periods = int((now - scheduled) // interval)
                next_at = scheduled + interval * periods
                if next_at <= scheduled:
                    next_at = scheduled + interval
                reason = "UNACKNOWLEDGED" if reminder.delivery_status == "DISPATCHED" else "DELIVERY_FAILED"
                reminder.scheduled_at = next_at
                reminder.delivery_status = "PENDING"
                reminder.delivery_attempts = 0
                reminder.next_attempt_at = None
                reminder.last_dispatched_at = None
                reminder.latest_acknowledgement = "MISSED"
                reminder.acknowledged_at = None
                self._event(session, reminder.id, "MISSED", reason)
                rolled.append(reminder.id)
            session.flush()
        return rolled

    def escalation_candidates(self, now, repeat_after, max_escalations, max_priority=None):
        """Dispatched, unacknowledged reminders due for another (escalated) notice."""
        result = []
        with transactional_session() as session:
            query = session.query(Reminder).filter(
                Reminder.status == "ACTIVE",
                Reminder.delivery_status == "DISPATCHED",
                Reminder.last_dispatched_at.isnot(None),
            )
            if max_priority is not None:
                query = query.filter(Reminder.priority <= max_priority)
            for reminder in query.order_by(Reminder.priority.asc(), Reminder.id.asc()).all():
                first_dispatch_event = session.query(func.max(ReminderEvent.id)).filter(
                    ReminderEvent.reminder_id == reminder.id,
                    ReminderEvent.event_type == "DISPATCHED",
                ).scalar() or 0
                level = session.query(ReminderEvent).filter(
                    ReminderEvent.reminder_id == reminder.id,
                    ReminderEvent.event_type == "ESCALATED",
                    ReminderEvent.id > first_dispatch_event,
                ).count()
                if level >= max_escalations:
                    continue
                # Time since the most recent notice (dispatch or escalation).
                last_notice = self._aware(reminder.last_dispatched_at)
                if last_notice is None or now - last_notice < repeat_after:
                    continue
                item = self._serialize(reminder)
                item["escalation_level"] = level + 1
                result.append(item)
        return result

    def mark_notice(self, reminder_id, now):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None:
                return False
            reminder.last_dispatched_at = now
            return True

    def medication_acknowledgements(self, since):
        """Per-reminder counts of user-reported outcomes for medication reminders."""
        with transactional_session() as session:
            rows = session.query(ReminderEvent.reminder_id, ReminderEvent.event_type,
                                 ReminderEvent.details, Reminder.title).join(
                Reminder, Reminder.id == ReminderEvent.reminder_id
            ).filter(
                Reminder.kind == "MEDICATION",
                ReminderEvent.created_at >= since,
                ReminderEvent.event_type.in_(("ACKNOWLEDGED", "MISSED", "SNOOZED")),
            ).all()
            return [
                {"reminder_id": r[0], "event_type": r[1], "details": r[2], "title": r[3]}
                for r in rows
            ]

    def snooze(self, reminder_id, until, now):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None or reminder.status != "ACTIVE":
                return None
            reminder.scheduled_at = until
            reminder.delivery_status = "PENDING"
            reminder.delivery_attempts = 0
            reminder.next_attempt_at = None
            reminder.latest_acknowledgement = "SNOOZED"
            reminder.acknowledged_at = now
            self._event(session, reminder_id, "SNOOZED")
            session.flush()
            return self._serialize(reminder)

    def cancel(self, reminder_id):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None or reminder.status != "ACTIVE":
                return False
            reminder.status = "CANCELLED"
            reminder.delivery_status = "CANCELLED"
            self._event(session, reminder_id, "CANCELLED")
            return True

    def delete(self, reminder_id):
        with transactional_session() as session:
            reminder = session.get(Reminder, reminder_id)
            if reminder is None:
                return False
            session.delete(reminder)
            return True

    def events(self, reminder_id):
        with transactional_session() as session:
            if session.get(Reminder, reminder_id) is None:
                return None
            rows = session.query(ReminderEvent).filter(
                ReminderEvent.reminder_id == reminder_id
            ).order_by(ReminderEvent.id.asc()).all()
            return [
                {
                    "id": row.id,
                    "event_type": row.event_type,
                    "details": row.details,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    def recent_events(self, limit=100):
        """Return recent lifecycle metadata without reminder message content."""
        with transactional_session() as session:
            rows = session.query(ReminderEvent).order_by(
                ReminderEvent.created_at.desc(),
                ReminderEvent.id.desc(),
            ).limit(limit).all()
            return [
                {
                    "id": row.id,
                    "reminder_id": row.reminder_id,
                    "event_type": row.event_type,
                    "created_at": row.created_at,
                }
                for row in rows
            ]
