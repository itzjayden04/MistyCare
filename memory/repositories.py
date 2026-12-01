
"""
MistyCare - Specialized Memory Repositories

Provides specialized repository operations for:

1. Conversations
2. Conversation messages
3. Persistent memory entries
"""

from sqlalchemy import desc

from database.session_manager import transactional_session
from database.schema import (
    Conversation,
    ConversationMessage,
    MemoryEntry
)

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("MistyCare.MemoryRepositories")


# ==========================================
# CONVERSATION REPOSITORY
# ==========================================

class ConversationRepository:

    """
    Specialized repository for conversation management.
    """

    # --------------------------------------
    # CREATE CONVERSATION
    # --------------------------------------

    def create_conversation(
        self,
        title=None
    ):

        try:

            with transactional_session() as session:

                conversation = Conversation(
                    title=title,
                    status="ACTIVE"
                )

                session.add(conversation)

                session.flush()

                conversation_id = conversation.id

                logger.info(
                    "Conversation created: %s",
                    conversation_id
                )

                return conversation_id

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # ADD MESSAGE
    # --------------------------------------

    def add_message(
        self,
        conversation_id,
        role,
        content
    ):

        """
        Add a message to an existing conversation.
        """

        try:

            if role not in (
                "USER",
                "ASSISTANT",
                "SYSTEM"
            ):

                raise ValueError(
                    "Role must be USER, ASSISTANT or SYSTEM."
                )

            if not isinstance(content, str) or not content.strip():

                raise ValueError(
                    "Message content must be a non-empty string."
                )

            with transactional_session() as session:

                conversation = session.get(
                    Conversation,
                    conversation_id
                )

                if conversation is None:

                    raise ValueError(
                        "Conversation does not exist."
                    )

                message = ConversationMessage(

                    conversation_id=conversation_id,

                    role=role,

                    content=content

                )

                session.add(message)

                session.flush()

                message_id = message.id

                logger.info(
                    "Message added to conversation %s.",
                    conversation_id
                )

                return message_id

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET CONVERSATION
    # --------------------------------------

    def get_conversation(
        self,
        conversation_id
    ):

        """
        Retrieve conversation metadata.
        """

        try:

            with transactional_session() as session:

                conversation = session.get(
                    Conversation,
                    conversation_id
                )

                if conversation is None:

                    return None

                return {

                    "id": conversation.id,

                    "title": conversation.title,

                    "status": conversation.status,

                    "created_at": conversation.created_at,

                    "updated_at": conversation.updated_at

                }

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET CONVERSATION MESSAGES
    # --------------------------------------

    def get_messages(
        self,
        conversation_id,
        limit=None
    ):

        """
        Retrieve messages from a conversation
        in chronological order.
        """

        try:

            with transactional_session() as session:

                query = session.query(
                    ConversationMessage
                ).filter(
                    ConversationMessage.conversation_id
                    == conversation_id
                ).order_by(
                    ConversationMessage.id.asc()
                )

                if limit is not None:

                    if (
                        not isinstance(limit, int)
                        or isinstance(limit, bool)
                        or limit <= 0
                    ):

                        raise ValueError(
                            "Limit must be a positive integer."
                        )

                    query = query.limit(limit)

                messages = query.all()

                return [

                    {

                        "id": message.id,

                        "conversation_id": message.conversation_id,

                        "role": message.role,

                        "content": message.content,

                        "created_at": message.created_at

                    }

                    for message in messages

                ]

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET ALL CONVERSATIONS
    # --------------------------------------

    def get_all_conversations(
        self,
        limit=None
    ):

        """
        Retrieve conversation metadata
        ordered from newest to oldest.
        """

        try:

            with transactional_session() as session:

                query = session.query(
                    Conversation
                ).order_by(
                    desc(Conversation.id)
                )

                if limit is not None:

                    if (
                        not isinstance(limit, int)
                        or isinstance(limit, bool)
                        or limit <= 0
                    ):

                        raise ValueError(
                            "Limit must be a positive integer."
                        )

                    query = query.limit(limit)

                conversations = query.all()

                return [

                    {

                        "id": conversation.id,

                        "title": conversation.title,

                        "status": conversation.status,

                        "created_at": conversation.created_at,

                        "updated_at": conversation.updated_at

                    }

                    for conversation in conversations

                ]

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # UPDATE CONVERSATION STATUS
    # --------------------------------------

    def update_status(
        self,
        conversation_id,
        status
    ):

        """
        Update a conversation's status.
        """

        try:

            if not isinstance(status, str) or not status.strip():

                raise ValueError(
                    "Status must be a non-empty string."
                )

            with transactional_session() as session:

                conversation = session.get(
                    Conversation,
                    conversation_id
                )

                if conversation is None:

                    return False

                conversation.status = status

                logger.info(
                    "Conversation status updated."
                )

                return True

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise

    # --------------------------------------
    # DELETE CONVERSATION
    # --------------------------------------

    def delete_conversation(
        self,
        conversation_id
    ):

        """
        Delete a conversation.

        Associated messages are deleted through
        the configured relationship cascade.
        """

        try:

            with transactional_session() as session:

                conversation = session.get(
                    Conversation,
                    conversation_id
                )

                if conversation is None:

                    return False

                session.delete(
                    conversation
                )

                logger.info(
                    "Conversation deleted: %s",
                    conversation_id
                )

                return True

        except Exception as error:

            handle_error(
                module_name="ConversationRepository",
                error=error
            )

            raise


# ==========================================
# MEMORY REPOSITORY
# ==========================================

class MemoryRepository:

    """
    Specialized repository for persistent memories.
    """

    # --------------------------------------
    # CREATE MEMORY
    # --------------------------------------

    def create_memory(
        self,
        content,
        category="GENERAL",
        source=None
    ):

        """
        Create a persistent memory entry.
        """

        try:

            if not isinstance(content, str) or not content.strip():

                raise ValueError(
                    "Memory content must be a non-empty string."
                )

            if not isinstance(category, str) or not category.strip():

                raise ValueError(
                    "Memory category must be a non-empty string."
                )

            with transactional_session() as session:

                memory = MemoryEntry(

                    content=content.strip(),

                    category=category.strip().upper(),

                    source=source,

                    is_active=True

                )

                session.add(memory)

                session.flush()

                memory_id = memory.id

                logger.info(
                    "Memory created: %s",
                    memory_id
                )

                return memory_id

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET MEMORY BY ID
    # --------------------------------------

    def get_memory(
        self,
        memory_id
    ):

        """
        Retrieve a memory entry by ID.
        """

        try:

            with transactional_session() as session:

                memory = session.get(
                    MemoryEntry,
                    memory_id
                )

                if memory is None:

                    return None

                return {

                    "id": memory.id,

                    "category": memory.category,

                    "content": memory.content,

                    "source": memory.source,

                    "is_active": memory.is_active,

                    "created_at": memory.created_at,

                    "updated_at": memory.updated_at

                }

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET ACTIVE MEMORIES
    # --------------------------------------

    def get_active_memories(
        self,
        limit=None
    ):

        """
        Retrieve active memory entries.
        """

        try:

            with transactional_session() as session:

                query = session.query(
                    MemoryEntry
                ).filter(
                    MemoryEntry.is_active.is_(True)
                ).order_by(
                    MemoryEntry.id.asc()
                )

                if limit is not None:

                    if (
                        not isinstance(limit, int)
                        or isinstance(limit, bool)
                        or limit <= 0
                    ):

                        raise ValueError(
                            "Limit must be a positive integer."
                        )

                    query = query.limit(limit)

                memories = query.all()

                return [

                    {

                        "id": memory.id,

                        "category": memory.category,

                        "content": memory.content,

                        "source": memory.source,

                        "is_active": memory.is_active,

                        "created_at": memory.created_at,

                        "updated_at": memory.updated_at

                    }

                    for memory in memories

                ]

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # GET MEMORIES BY CATEGORY
    # --------------------------------------

    def get_by_category(
        self,
        category,
        active_only=True
    ):

        """
        Retrieve memory entries by category.
        """

        try:

            with transactional_session() as session:

                query = session.query(
                    MemoryEntry
                ).filter(
                    MemoryEntry.category
                    == category.upper()
                )

                if active_only:

                    query = query.filter(
                        MemoryEntry.is_active.is_(True)
                    )

                memories = query.order_by(
                    MemoryEntry.id.asc()
                ).all()

                return [

                    {

                        "id": memory.id,

                        "category": memory.category,

                        "content": memory.content,

                        "source": memory.source,

                        "is_active": memory.is_active,

                        "created_at": memory.created_at,

                        "updated_at": memory.updated_at

                    }

                    for memory in memories

                ]

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # UPDATE MEMORY
    # --------------------------------------

    def update_memory(
        self,
        memory_id,
        content=None,
        category=None,
        source=None
    ):

        """
        Update memory content or metadata.
        """

        try:

            with transactional_session() as session:

                memory = session.get(
                    MemoryEntry,
                    memory_id
                )

                if memory is None:

                    return False

                if content is not None:

                    if (
                        not isinstance(content, str)
                        or not content.strip()
                    ):

                        raise ValueError(
                            "Memory content must be non-empty."
                        )

                    memory.content = content.strip()

                if category is not None:

                    if (
                        not isinstance(category, str)
                        or not category.strip()
                    ):

                        raise ValueError(
                            "Category must be non-empty."
                        )

                    memory.category = category.strip().upper()

                if source is not None:

                    memory.source = source

                logger.info(
                    "Memory updated: %s",
                    memory_id
                )

                return True

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # DEACTIVATE MEMORY
    # --------------------------------------

    def deactivate_memory(
        self,
        memory_id
    ):

        """
        Deactivate a memory without deleting it.
        """

        try:

            with transactional_session() as session:

                memory = session.get(
                    MemoryEntry,
                    memory_id
                )

                if memory is None:

                    return False

                memory.is_active = False

                logger.info(
                    "Memory deactivated: %s",
                    memory_id
                )

                return True

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # REACTIVATE MEMORY
    # --------------------------------------

    def reactivate_memory(
        self,
        memory_id
    ):

        """
        Reactivate a previously deactivated memory.
        """

        try:

            with transactional_session() as session:

                memory = session.get(
                    MemoryEntry,
                    memory_id
                )

                if memory is None:

                    return False

                memory.is_active = True

                logger.info(
                    "Memory reactivated: %s",
                    memory_id
                )

                return True

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise

    # --------------------------------------
    # DELETE MEMORY
    # --------------------------------------

    def delete_memory(
        self,
        memory_id
    ):

        """
        Permanently delete a memory entry.
        """

        try:

            with transactional_session() as session:

                memory = session.get(
                    MemoryEntry,
                    memory_id
                )

                if memory is None:

                    return False

                session.delete(
                    memory
                )

                logger.info(
                    "Memory permanently deleted: %s",
                    memory_id
                )

                return True

        except Exception as error:

            handle_error(
                module_name="MemoryRepository",
                error=error
            )

            raise
