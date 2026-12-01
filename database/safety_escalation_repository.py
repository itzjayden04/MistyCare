"""Transactional persistence and safety-event audit for simulated escalation."""

from database.schema import SafetyContactAttempt, SafetyEscalation, SafetyEvent, SafetyEventAudit
from database.session_manager import transactional_session


class SafetyEscalationRepository:
    MAX_ATTEMPTS = 3

    @staticmethod
    def _serialize(row):
        return {
            "id": row.id,
            "safety_event_id": row.safety_event_id,
            "priority": row.priority,
            "status": row.status,
            "attempt_count": row.attempt_count,
            "last_attempt_at": row.last_attempt_at,
            "acknowledged_by": row.acknowledged_by,
            "acknowledged_at": row.acknowledged_at,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    @staticmethod
    def _audit(session, event_id, action, actor, note=None):
        session.add(SafetyEventAudit(
            safety_event_id=event_id,
            action=action,
            actor=actor,
            note=note,
        ))

    def create(self, event_id, priority, actor):
        with transactional_session() as session:
            event = session.get(SafetyEvent, event_id)
            if event is None:
                return None, "NOT_FOUND"
            if event.review_outcome != "CONFIRMED":
                return None, "REVIEW_REQUIRED"
            existing = session.query(SafetyEscalation).filter(
                SafetyEscalation.safety_event_id == event_id
            ).one_or_none()
            if existing is not None:
                return self._serialize(existing), "EXISTS"
            row = SafetyEscalation(
                safety_event_id=event_id,
                priority=priority,
                status="QUEUED_SIMULATION",
                attempt_count=0,
            )
            session.add(row)
            session.flush()
            self._audit(session, event_id, "ESCALATION_QUEUED_SIMULATION", actor)
            return self._serialize(row), None

    def get(self, escalation_id):
        with transactional_session() as session:
            row = session.get(SafetyEscalation, escalation_id)
            return self._serialize(row) if row else None

    def list(self, limit=100):
        with transactional_session() as session:
            rows = session.query(SafetyEscalation).order_by(
                SafetyEscalation.created_at.desc(),
                SafetyEscalation.id.desc(),
            ).limit(limit).all()
            return [self._serialize(row) for row in rows]

    def record_attempt(self, escalation_id, result, actor, note, attempted_at):
        with transactional_session() as session:
            row = session.get(SafetyEscalation, escalation_id)
            if row is None:
                return None, "NOT_FOUND"
            if row.status not in {"QUEUED_SIMULATION", "RETRY_PENDING"}:
                return self._serialize(row), "INVALID_STATE"
            if row.attempt_count >= self.MAX_ATTEMPTS:
                row.status = "FAILED"
                return self._serialize(row), "MAX_ATTEMPTS"
            row.attempt_count += 1
            row.last_attempt_at = attempted_at
            if result == "SIMULATED_DELIVERED":
                row.status = "SIMULATED_DELIVERED"
            elif row.attempt_count >= self.MAX_ATTEMPTS:
                row.status = "FAILED"
            else:
                row.status = "RETRY_PENDING"
            self._audit(session, row.safety_event_id, result, actor, note)
            session.flush()
            return self._serialize(row), None

    def acknowledge(self, escalation_id, actor, note, acknowledged_at):
        with transactional_session() as session:
            row = session.get(SafetyEscalation, escalation_id)
            if row is None:
                return None, "NOT_FOUND"
            if row.status != "SIMULATED_DELIVERED":
                return self._serialize(row), "INVALID_STATE"
            row.status = "ACKNOWLEDGED"
            row.acknowledged_by = actor
            row.acknowledged_at = acknowledged_at
            self._audit(session, row.safety_event_id, "ESCALATION_ACKNOWLEDGED", actor, note)
            session.flush()
            return self._serialize(row), None

    def record_contact_attempt(
        self, escalation_id, contact_slot, channel, result, actor, attempted_at
    ):
        with transactional_session() as session:
            escalation = session.get(SafetyEscalation, escalation_id)
            if escalation is None:
                return None, "NOT_FOUND"
            if escalation.status not in {"QUEUED_SIMULATION", "RETRY_PENDING"}:
                return None, "INVALID_STATE"
            if escalation.attempt_count >= self.MAX_ATTEMPTS:
                escalation.status = "FAILED"
                return None, "MAX_ATTEMPTS"

            escalation.attempt_count += 1
            escalation.last_attempt_at = attempted_at
            attempt = SafetyContactAttempt(
                escalation_id=escalation_id,
                contact_slot=contact_slot,
                channel=channel,
                result=result,
                actor=actor,
            )
            session.add(attempt)
            event = session.get(SafetyEvent, escalation.safety_event_id)
            if result == "SIMULATED_CONNECTED":
                escalation.status = "SIMULATED_DELIVERED"
            elif escalation.attempt_count >= self.MAX_ATTEMPTS:
                escalation.status = "FAILED"
            else:
                escalation.status = "RETRY_PENDING"
            action = f"CONTACT_{channel}_SIMULATED_{result.removeprefix('SIMULATED_')}"
            self._audit(
                session,
                escalation.safety_event_id,
                action,
                actor,
                f"slot={contact_slot}",
            )
            session.flush()
            return {
                "id": attempt.id,
                "escalation_id": escalation_id,
                "safety_event_id": event.id if event else None,
                "contact_slot": contact_slot,
                "channel": channel,
                "result": result,
                "actor": actor,
                "created_at": attempt.created_at,
                "escalation": self._serialize(escalation),
            }, None

    def contact_attempts(self, escalation_id):
        with transactional_session() as session:
            if session.get(SafetyEscalation, escalation_id) is None:
                return None
            rows = session.query(SafetyContactAttempt).filter(
                SafetyContactAttempt.escalation_id == escalation_id
            ).order_by(SafetyContactAttempt.id.asc()).all()
            return [
                {
                    "id": row.id,
                    "escalation_id": row.escalation_id,
                    "contact_slot": row.contact_slot,
                    "channel": row.channel,
                    "result": row.result,
                    "actor": row.actor,
                    "created_at": row.created_at,
                }
                for row in rows
            ]
