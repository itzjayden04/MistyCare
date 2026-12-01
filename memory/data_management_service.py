"""Transactional personal-data operations with metadata-only audit events."""

from database.schema import (
    Conversation,
    ConversationMessage,
    DataManagementAudit,
    MemoryEntry,
)
from database.session_manager import transactional_session
from sqlalchemy import desc, func
from memory.validation import (
    validate_memory_category,
    validate_memory_content,
    validate_memory_source,
)


class PersonalDataManagementService:
    """Keep supported exports/mutations and their audit entries atomic."""

    @staticmethod
    def _add_audit(session, action, entity_type, entity_id):
        session.add(DataManagementAudit(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor="LOCAL_API",
        ))

    def export_session_messages(self, session_id, limit=1000):
        if not isinstance(session_id, int) or isinstance(session_id, bool) or session_id < 1:
            raise ValueError("session_id must be a positive integer.")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 5000:
            raise ValueError("limit must be an integer from 1 to 5000.")
        with transactional_session() as session:
            if session.get(Conversation, session_id) is None:
                return None
            messages = session.query(ConversationMessage).filter_by(
                conversation_id=session_id,
            ).order_by(ConversationMessage.id.asc()).limit(limit).all()
            result = [
                {
                    "id": message.id,
                    "conversation_id": message.conversation_id,
                    "role": message.role,
                    "content": message.content,
                    "created_at": message.created_at,
                }
                for message in messages
            ]
            self._add_audit(session, "SESSION_EXPORT", "SESSION", session_id)
            session.flush()
            return result

    def get_session_summary_data(self, session_id, include_messages=False):
        """Read bounded summary data and audit the access atomically."""
        if not isinstance(session_id, int) or isinstance(session_id, bool) or session_id < 1:
            raise ValueError("session_id must be a positive integer.")
        if not isinstance(include_messages, bool):
            raise ValueError("include_messages must be a boolean.")
        with transactional_session() as session:
            conversation = session.get(Conversation, session_id)
            if conversation is None:
                return None
            query = session.query(ConversationMessage).filter_by(
                conversation_id=session_id,
            )
            message_count = query.count()
            role_counts = {
                str(role).upper(): int(count)
                for role, count in session.query(
                    ConversationMessage.role,
                    func.count(ConversationMessage.id),
                ).filter_by(conversation_id=session_id).group_by(ConversationMessage.role).all()
            }
            first_message_at, last_message_at = session.query(
                func.min(ConversationMessage.created_at),
                func.max(ConversationMessage.created_at),
            ).filter_by(conversation_id=session_id).one()
            rows = query.order_by(ConversationMessage.id.desc()).limit(100).all() if include_messages else []
            rows.reverse()
            messages = [
                {
                    "role": item.role,
                    "content": item.content,
                    "created_at": item.created_at,
                }
                for item in rows
            ]
            action = "SESSION_AI_SUMMARY" if include_messages else "SESSION_SUMMARY"
            self._add_audit(session, action, "SESSION", session_id)
            session.flush()
            return {
                "status": conversation.status,
                "created_at": conversation.created_at,
                "messages": messages,
                "message_count": message_count,
                "user_message_count": role_counts.get("USER", 0),
                "assistant_message_count": role_counts.get("ASSISTANT", 0),
                "first_message_at": first_message_at,
                "last_message_at": last_message_at,
            }

    def list_sessions(self, limit=50):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValueError("limit must be an integer from 1 to 200.")
        with transactional_session() as session:
            rows = session.query(Conversation).order_by(desc(Conversation.id)).limit(limit).all()
            result = [
                {
                    "id": row.id,
                    "title": row.title,
                    "status": row.status,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ]
            self._add_audit(session, "SESSION_LIST", "SESSION", None)
            session.flush()
            return result

    def list_memories(self, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500.")
        with transactional_session() as session:
            rows = session.query(MemoryEntry).filter(
                MemoryEntry.is_active.is_(True),
            ).order_by(MemoryEntry.id.asc()).limit(limit).all()
            result = [
                {
                    "id": row.id,
                    "category": row.category,
                    "content": row.content,
                    "source": row.source,
                    "is_active": row.is_active,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ]
            self._add_audit(session, "MEMORY_LIST", "MEMORY", None)
            session.flush()
            return result

    def list_preferences(self):
        with transactional_session() as session:
            rows = session.query(MemoryEntry).filter(
                MemoryEntry.category == "PREFERENCE",
                MemoryEntry.is_active.is_(True),
            ).order_by(MemoryEntry.id.asc()).all()
            result = [
                {
                    "id": row.id,
                    "category": row.category,
                    "content": row.content,
                    "source": row.source,
                    "is_active": row.is_active,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ]
            self._add_audit(session, "PREFERENCE_LIST", "MEMORY", None)
            session.flush()
            return {"success": True, "preferences": result}

    def delete_session(self, session_id):
        if not isinstance(session_id, int) or isinstance(session_id, bool) or session_id < 1:
            raise ValueError("session_id must be a positive integer.")
        with transactional_session() as session:
            conversation = session.get(Conversation, session_id)
            if conversation is None:
                return False
            session.delete(conversation)
            self._add_audit(session, "SESSION_DELETE", "SESSION", session_id)
            session.flush()
            return True

    def delete_memory(self, memory_id):
        if not isinstance(memory_id, int) or isinstance(memory_id, bool) or memory_id < 1:
            raise ValueError("memory_id must be a positive integer.")
        with transactional_session() as session:
            memory = session.get(MemoryEntry, memory_id)
            if memory is None:
                return False
            session.delete(memory)
            self._add_audit(session, "MEMORY_DELETE", "MEMORY", memory_id)
            session.flush()
            return True

    def save_preference(self, preference):
        content = validate_memory_content(preference)
        category = validate_memory_category("PREFERENCE")
        source = validate_memory_source("COMPANION_SETTINGS")
        with transactional_session() as session:
            memory = MemoryEntry(
                category=category,
                content=content,
                source=source,
                is_active=True,
            )
            session.add(memory)
            session.flush()
            self._add_audit(session, "PREFERENCE_SAVE", "MEMORY", memory.id)
            session.flush()
            return {"success": True, "memory_id": memory.id}
