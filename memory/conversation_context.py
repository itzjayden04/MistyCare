
"""
MistyCare - Conversation Context Manager

Combines recent conversation history and relevant
persistent memories into a unified context payload.

This module does not communicate with an LLM.
"""


from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error

from memory.memory_service import MemoryService
from memory.memory_orchestrator import MemoryOrchestrator


# ==========================================
# CONFIGURATION
# ==========================================

DEFAULT_HISTORY_LIMIT = 10

MAX_HISTORY_LIMIT = 100

MAX_MESSAGE_CONTENT_LENGTH = 20000


# ==========================================
# CONVERSATION CONTEXT MANAGER
# ==========================================

class ConversationContextManager:

    """
    Combines conversation history and persistent
    memory context into a unified payload.
    """

    def __init__(self):

        self.logger = setup_logger(
            "ConversationContextManager"
        )

        self.memory_service = MemoryService()

        self.memory_orchestrator = (
            MemoryOrchestrator()
        )


    # ==========================================
    # RECORD FIELD ACCESS
    # ==========================================

    def _get_field(
        self,
        record,
        field_name,
        default=None
    ):

        """
        Supports dictionary and object records.
        """

        if isinstance(record, dict):

            return record.get(
                field_name,
                default
            )

        return getattr(
            record,
            field_name,
            default
        )


    # ==========================================
    # NORMALIZE MESSAGE
    # ==========================================

    def _normalize_message(self, message):

        """
        Normalize a message into a dictionary.
        """

        role = self._get_field(
            message,
            "role",
            ""
        )

        content = self._get_field(
            message,
            "content",
            ""
        )


        if not isinstance(role, str):

            role = ""


        if not isinstance(content, str):

            content = ""


        role = role.strip().upper()


        if role not in {

            "USER",

            "ASSISTANT",

            "SYSTEM"

        }:

            return None


        content = content.strip()


        if not content:

            return None


        if len(content) > MAX_MESSAGE_CONTENT_LENGTH:

            content = content[
                :MAX_MESSAGE_CONTENT_LENGTH
            ]


        return {

            "role": role,

            "content": content

        }


    # ==========================================
    # PREPARE CONVERSATION CONTEXT
    # ==========================================

    def prepare_context(
        self,
        conversation_id,
        current_message,
        history_limit=DEFAULT_HISTORY_LIMIT,
        memory_limit=5,
        memory_category=None
    ):

        """
        Prepare recent conversation history
        and relevant persistent memories.

        Args:
            conversation_id: Conversation ID.
            current_message: Current user message.
            history_limit: Number of previous
                conversation messages to retrieve.
            memory_limit: Number of relevant memories.
            memory_category: Optional memory filter.

        Returns:
            Unified context payload.
        """

        try:

            # ==================================
            # VALIDATE INPUT
            # ==================================

            if (

                not isinstance(
                    conversation_id,
                    int
                )

                or isinstance(
                    conversation_id,
                    bool
                )

                or conversation_id < 1

            ):

                raise ValueError(
                    "Conversation ID must "
                    "be a positive integer."
                )


            if not isinstance(
                current_message,
                str
            ):

                raise ValueError(
                    "Current message must be a string."
                )


            current_message = (
                current_message.strip()
            )


            if not current_message:

                raise ValueError(
                    "Current message cannot be empty."
                )


            if (

                not isinstance(
                    history_limit,
                    int
                )

                or isinstance(
                    history_limit,
                    bool
                )

                or history_limit < 1

                or history_limit > MAX_HISTORY_LIMIT

            ):

                raise ValueError(
                    "History limit must be between "
                    "1 and 100."
                )


            if (

                not isinstance(
                    memory_limit,
                    int
                )

                or isinstance(
                    memory_limit,
                    bool
                )

                or memory_limit < 1

            ):

                raise ValueError(
                    "Memory limit must be "
                    "a positive integer."
                )


            # ==================================
            # LOAD CONVERSATION HISTORY
            # ==================================

            history = (

                self.memory_service
                .get_conversation_history(

                    conversation_id,

                    limit=history_limit

                )

            )


            if not isinstance(
                history,
                list
            ):

                history = []


            normalized_history = []


            for message in history:

                normalized_message = (

                    self._normalize_message(
                        message
                    )

                )


                if normalized_message:

                    normalized_history.append(

                        normalized_message

                    )


            # ==================================
            # RETRIEVE RELEVANT MEMORIES
            # ==================================

            memory_result = (

                self.memory_orchestrator
                .prepare_context(

                    query=current_message,

                    limit=memory_limit,

                    category=memory_category

                )

            )


            # ==================================
            # PREPARE UNIFIED PAYLOAD
            # ==================================

            payload = {

                "success": True,

                "conversation_id": (
                    conversation_id
                ),

                "current_message": (
                    current_message
                ),

                "conversation_history": (
                    normalized_history
                ),

                "memory_context": (

                    memory_result.get(
                        "context",
                        ""
                    )

                ),

                "retrieved_memories": (

                    memory_result.get(
                        "memories",
                        []
                    )

                ),

                "history_count": (

                    len(
                        normalized_history
                    )

                ),

                "memory_count": (

                    memory_result.get(
                        "memory_count",
                        0
                    )

                )

            }


            # ==================================
            # LOG RESULT
            # ==================================

            self.logger.info(

                "Conversation context prepared. "
                "Conversation ID: %s | "
                "History: %s | "
                "Memories: %s",

                conversation_id,

                payload[
                    "history_count"
                ],

                payload[
                    "memory_count"
                ]

            )


            return payload


        except Exception as error:

            handle_error(

                "ConversationContextManager",

                error

            )


            return {

                "success": False,

                "conversation_id": (
                    conversation_id
                ),

                "current_message": (
                    current_message
                    if isinstance(
                        current_message,
                        str
                    )
                    else ""
                ),

                "conversation_history": [],

                "memory_context": "",

                "retrieved_memories": [],

                "history_count": 0,

                "memory_count": 0

            }
