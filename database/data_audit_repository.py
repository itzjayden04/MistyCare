"""Persistence for metadata-only personal data management audit events."""

from database.schema import DataManagementAudit
from database.session_manager import transactional_session


class DataManagementAuditRepository:
    """Record data operations without storing message or memory contents."""

    ALLOWED_ACTIONS = {
        "SESSION_LIST", "SESSION_EXPORT", "SESSION_DELETE",
        "SESSION_SUMMARY", "SESSION_AI_SUMMARY",
        "MEMORY_LIST", "MEMORY_DELETE", "PREFERENCE_LIST", "PREFERENCE_SAVE",
        "COMMUNICATION_STYLE_READ", "COMMUNICATION_STYLE_SAVE", "COMMUNICATION_STYLE_APPLIED",
        "PROACTIVE_SETTINGS_READ", "PROACTIVE_SETTINGS_SAVE",
        "PERSON_FAMILIARITY_READ", "PERSON_FAMILIARITY_SAVE", "PERSON_FAMILIARITY_DELETE",
        "TOPIC_PROFILE_READ", "TOPIC_PROFILE_SAVE", "TOPIC_PROFILE_APPLIED",
    }
    ALLOWED_ENTITIES = {"SESSION", "MEMORY", "PROFILE"}

    def record(self, action, entity_type, entity_id=None):
        if action not in self.ALLOWED_ACTIONS:
            raise ValueError("Unsupported data audit action.")
        if entity_type not in self.ALLOWED_ENTITIES:
            raise ValueError("Unsupported data audit entity type.")
        if entity_id is not None and (
            not isinstance(entity_id, int) or isinstance(entity_id, bool) or entity_id < 1
        ):
            raise ValueError("entity_id must be a positive integer when provided.")
        with transactional_session() as session:
            entry = DataManagementAudit(
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                actor="LOCAL_API",
            )
            session.add(entry)
            session.flush()
            return {"id": entry.id, "action": entry.action, "entity_type": entry.entity_type}

    def list_recent(self, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500.")
        with transactional_session() as session:
            rows = session.query(DataManagementAudit).order_by(
                DataManagementAudit.created_at.desc(),
                DataManagementAudit.id.desc(),
            ).limit(limit).all()
            return [
                {
                    "id": row.id,
                    "action": row.action,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "actor": row.actor,
                    "created_at": row.created_at,
                }
                for row in rows
            ]
