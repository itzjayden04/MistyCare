
"""
AIstyCARE - Memory Service

Application-level service for managing:
1. Conversations
2. Conversation messages
3. Persistent memory entries

Includes centralized input validation.
"""

from memory.repositories import (
    ConversationRepository,
    MemoryRepository
)

from memory.validation import (
    validate_memory_content,
    validate_memory_category,
    validate_memory_source,
    validate_conversation_title,
    validate_message_content,
    validate_message_role
)

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("AIstyCARE.MemoryService")


# ==========================================
# MEMORY SERVICE
# ==========================================

class MemoryService:

    """
    Central service for conversation and memory management.
    """

    # --------------------------------------
    # INITIALIZATION
    # --------------------------------------

    def __init__(self):

        self.conversation_repository = (
            ConversationRepository()
        )

        self.memory_repository = (
            MemoryRepository()
        )

        logger.info(
            "Memory service initialized."
        )

    # ======================================
    # CONVERSATION OPERATIONS
    # ======================================

    # --------------------------------------
    # CREATE CONVERSATION
    # --------------------------------------

    def create_conversation(
        self,
        title=None
    ):

        try:

            title = validate_conversation_title(
                title
            )

            return self.conversation_repository.create_conversation(
                title=title
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # STORE MESSAGE
    # --------------------------------------

    def store_message(
        self,
        conversation_id,
        role,
        content
    ):

        try:

            role = validate_message_role(
                role
            )

            content = validate_message_content(
                content
            )

            return self.conversation_repository.add_message(

                conversation_id,

                role,

                content

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            return self.conversation_repository.get_conversation(
                conversation_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # GET CONVERSATION HISTORY
    # --------------------------------------

    def get_conversation_history(
        self,
        conversation_id,
        limit=None
    ):

        try:

            if limit is not None:

                if (
                    not isinstance(limit, int)
                    or isinstance(limit, bool)
                    or limit <= 0
                ):

                    raise ValueError(
                        "Limit must be a positive integer."
                    )

            return self.conversation_repository.get_messages(

                conversation_id,

                limit=limit

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # LIST CONVERSATIONS
    # --------------------------------------

    def list_conversations(
        self,
        limit=None
    ):

        try:

            if limit is not None:

                if (
                    not isinstance(limit, int)
                    or isinstance(limit, bool)
                    or limit <= 0
                ):

                    raise ValueError(
                        "Limit must be a positive integer."
                    )

            return self.conversation_repository.get_all_conversations(
                limit=limit
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # UPDATE CONVERSATION STATUS
    # --------------------------------------

    def update_conversation_status(
        self,
        conversation_id,
        status
    ):

        try:

            if not isinstance(status, str) or not status.strip():

                raise ValueError(
                    "Status cannot be empty."
                )

            return self.conversation_repository.update_status(

                conversation_id,

                status.strip().upper()

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            return self.conversation_repository.delete_conversation(
                conversation_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # ======================================
    # PERSISTENT MEMORY OPERATIONS
    # ======================================

    # --------------------------------------
    # CREATE MEMORY
    # --------------------------------------

    def save_memory(
        self,
        content,
        category="GENERAL",
        source=None
    ):

        try:

            content = validate_memory_content(
                content
            )

            category = validate_memory_category(
                category
            )

            source = validate_memory_source(
                source
            )

            return self.memory_repository.create_memory(

                content=content,

                category=category,

                source=source

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # GET MEMORY
    # --------------------------------------

    def get_memory(
        self,
        memory_id
    ):

        try:

            return self.memory_repository.get_memory(
                memory_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            if limit is not None:

                if (
                    not isinstance(limit, int)
                    or isinstance(limit, bool)
                    or limit <= 0
                ):

                    raise ValueError(
                        "Limit must be a positive integer."
                    )

            return self.memory_repository.get_active_memories(
                limit=limit
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise

    # --------------------------------------
    # GET MEMORIES BY CATEGORY
    # --------------------------------------

    def get_memories_by_category(
        self,
        category,
        active_only=True
    ):

        try:

            category = validate_memory_category(
                category
            )

            if not isinstance(active_only, bool):

                raise ValueError(
                    "active_only must be a boolean."
                )

            return self.memory_repository.get_by_category(

                category,

                active_only=active_only

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            if content is not None:

                content = validate_memory_content(
                    content
                )

            if category is not None:

                category = validate_memory_category(
                    category
                )

            if source is not None:

                source = validate_memory_source(
                    source
                )

            return self.memory_repository.update_memory(

                memory_id,

                content=content,

                category=category,

                source=source

            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            return self.memory_repository.deactivate_memory(
                memory_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            return self.memory_repository.reactivate_memory(
                memory_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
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

        try:

            return self.memory_repository.delete_memory(
                memory_id
            )

        except Exception as error:

            handle_error(
                module_name="MemoryService",
                error=error
            )

            raise
