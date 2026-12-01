"""Transactional persistence for safety observations and review history."""

from database.schema import SafetyEvent, SafetyEventAudit, SafetyEscalation
from database.session_manager import transactional_session


class SafetyEventRepository:
    """Store observations separately from human review decisions."""

    @staticmethod
    def _serialize(event):
        return {
            "id": event.id,
            "event_type": event.event_type,
            "severity": event.severity,
            "confidence": event.confidence,
            "source": event.source,
            "details": event.details,
            "observed_at": event.observed_at,
            "status": event.status,
            "review_outcome": event.review_outcome,
            "reviewed_by": event.reviewed_by,
            "reviewed_at": event.reviewed_at,
            "created_at": event.created_at,
            "updated_at": event.updated_at,
        }

    @staticmethod
    def _audit(session, event_id, action, actor=None, note=None):
        session.add(SafetyEventAudit(
            safety_event_id=event_id,
            action=action,
            actor=actor,
            note=note,
        ))

    def create(self, values):
        with transactional_session() as session:
            event = SafetyEvent(**values)
            session.add(event)
            session.flush()
            self._audit(session, event.id, "OBSERVATION_RECORDED")
            return self._serialize(event)

    def get(self, event_id):
        with transactional_session() as session:
            event = session.get(SafetyEvent, event_id)
            return self._serialize(event) if event else None

    def list(self, limit=100, status=None, start_at=None, end_at=None):
        with transactional_session() as session:
            query = session.query(SafetyEvent)
            if status is not None:
                query = query.filter(SafetyEvent.status == status)
            if start_at is not None:
                query = query.filter(SafetyEvent.observed_at >= start_at)
            if end_at is not None:
                query = query.filter(SafetyEvent.observed_at <= end_at)
            rows = query.order_by(
                SafetyEvent.observed_at.desc(),
                SafetyEvent.id.desc(),
            ).limit(limit).all()
            return [self._serialize(row) for row in rows]

    def review(self, event_id, outcome, actor=None, note=None, reviewed_at=None):
        with transactional_session() as session:
            event = session.get(SafetyEvent, event_id)
            if event is None or event.status == "CLOSED":
                return None
            event.review_outcome = outcome
            event.reviewed_by = actor
            event.reviewed_at = reviewed_at
            event.status = {
                "FALSE_POSITIVE": "DISMISSED",
                "NEEDS_FOLLOW_UP": "FOLLOW_UP",
                "CONFIRMED": "REVIEWED",
            }[outcome]
            self._audit(session, event_id, outcome, actor, note)
            if outcome != "CONFIRMED":
                escalations = session.query(SafetyEscalation).filter(
                    SafetyEscalation.safety_event_id == event_id,
                    SafetyEscalation.status != "ACKNOWLEDGED",
                    SafetyEscalation.status != "CANCELLED_REVIEW_CHANGED",
                ).all()
                for escalation in escalations:
                    escalation.status = "CANCELLED_REVIEW_CHANGED"
                    self._audit(session, event_id, "ESCALATION_CANCELLED_REVIEW_CHANGED", actor)
            session.flush()
            return self._serialize(event)

    def change_status(self, event_id, status, actor=None, note=None):
        with transactional_session() as session:
            event = session.get(SafetyEvent, event_id)
            if event is None or event.status in {"CLOSED", "DISMISSED"}:
                return None
            event.status = status
            self._audit(session, event_id, status, actor, note)
            session.flush()
            return self._serialize(event)

    def audit(self, event_id):
        with transactional_session() as session:
            if session.get(SafetyEvent, event_id) is None:
                return None
            rows = session.query(SafetyEventAudit).filter(
                SafetyEventAudit.safety_event_id == event_id
            ).order_by(SafetyEventAudit.id.asc()).all()
            return [
                {
                    "id": row.id,
                    "action": row.action,
                    "actor": row.actor,
                    "note": row.note,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    def delete(self, event_id):
        with transactional_session() as session:
            event = session.get(SafetyEvent, event_id)
            if event is None:
                return False
            session.delete(event)
            return True
