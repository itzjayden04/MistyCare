
"""
AIstyCARE - Context Payload Validation

Validates unified conversation context payloads
before future AI integration.
"""


# ==========================================
# VALIDATION CONFIGURATION
# ==========================================

MAX_CURRENT_MESSAGE_LENGTH = 20000

MAX_MEMORY_CONTEXT_LENGTH = 6000

MAX_HISTORY_MESSAGES = 100

MAX_MEMORY_RECORDS = 100


ALLOWED_ROLES = {

    "USER",

    "ASSISTANT",

    "SYSTEM"

}


# ==========================================
# CONTEXT PAYLOAD VALIDATOR
# ==========================================

class ContextPayloadValidator:

    """
    Validates conversation context payloads.
    """

    # ======================================
    # VALIDATE TEXT
    # ======================================

    def _validate_text(
        self,
        value,
        field_name,
        max_length,
        allow_empty=False
    ):

        if not isinstance(value, str):

            raise ValueError(

                f"{field_name} must be a string."

            )


        value = value.strip()


        if (

            not value

            and not allow_empty

        ):

            raise ValueError(

                f"{field_name} cannot be empty."

            )


        if len(value) > max_length:

            raise ValueError(

                f"{field_name} exceeds "
                f"maximum length of "
                f"{max_length} characters."

            )


        return value


    # ======================================
    # VALIDATE HISTORY MESSAGE
    # ======================================

    def _validate_history_message(
        self,
        message
    ):

        if not isinstance(
            message,
            dict
        ):

            raise ValueError(

                "History message must be a dictionary."

            )


        role = message.get(
            "role"
        )


        content = message.get(
            "content"
        )


        if not isinstance(
            role,
            str
        ):

            raise ValueError(

                "History role must be a string."

            )


        role = role.strip().upper()


        if role not in ALLOWED_ROLES:

            raise ValueError(

                "Invalid history message role."

            )


        content = self._validate_text(

            content,

            "History message content",

            MAX_CURRENT_MESSAGE_LENGTH

        )


        return {

            "role": role,

            "content": content

        }


    # ======================================
    # VALIDATE MEMORY RECORD
    # ======================================

    def _validate_memory_record(
        self,
        memory
    ):

        if not isinstance(
            memory,
            dict
        ):

            raise ValueError(

                "Memory record must be a dictionary."

            )


        content = self._validate_text(

            memory.get(
                "content"
            ),

            "Memory content",

            MAX_CURRENT_MESSAGE_LENGTH

        )


        category = memory.get(
            "category",
            "GENERAL"
        )


        if not isinstance(
            category,
            str
        ):

            raise ValueError(

                "Memory category must be a string."

            )


        category = category.strip().upper()


        memory_id = memory.get(
            "id"
        )


        if memory_id is not None:

            if (

                not isinstance(
                    memory_id,
                    int
                )

                or isinstance(
                    memory_id,
                    bool
                )

                or memory_id < 1

            ):

                raise ValueError(

                    "Memory ID must be "
                    "a positive integer."

                )


        source = memory.get(
            "source"
        )


        if source is not None:

            if not isinstance(
                source,
                str
            ):

                raise ValueError(

                    "Memory source must be a string."

                )


            source = source.strip()


        return {

            "id": memory_id,

            "content": content,

            "category": category,

            "source": source

        }


    # ======================================
    # VALIDATE COMPLETE PAYLOAD
    # ======================================

    def validate_payload(
        self,
        payload
    ):

        """
        Validate a unified conversation payload.

        Returns:
            Validated payload dictionary.

        Raises:
            ValueError for invalid payloads.
        """

        if not isinstance(
            payload,
            dict
        ):

            raise ValueError(

                "Payload must be a dictionary."

            )


        if payload.get(
            "success"
        ) is not True:

            raise ValueError(

                "Payload must indicate success."

            )


        conversation_id = payload.get(
            "conversation_id"
        )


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

                "Conversation ID must be "
                "a positive integer."

            )


        current_message = self._validate_text(

            payload.get(
                "current_message"
            ),

            "Current message",

            MAX_CURRENT_MESSAGE_LENGTH

        )


        history = payload.get(
            "conversation_history"
        )


        if not isinstance(
            history,
            list
        ):

            raise ValueError(

                "Conversation history "
                "must be a list."

            )


        if len(history) > MAX_HISTORY_MESSAGES:

            raise ValueError(

                "Conversation history exceeds "
                "maximum message count."

            )


        validated_history = [

            self._validate_history_message(
                message
            )

            for message in history

        ]


        memory_context = self._validate_text(

            payload.get(
                "memory_context",
                ""
            ),

            "Memory context",

            MAX_MEMORY_CONTEXT_LENGTH,

            allow_empty=True

        )


        memories = payload.get(
            "retrieved_memories"
        )


        if not isinstance(
            memories,
            list
        ):

            raise ValueError(

                "Retrieved memories must be a list."

            )


        if len(memories) > MAX_MEMORY_RECORDS:

            raise ValueError(

                "Retrieved memories exceed "
                "maximum record count."

            )


        validated_memories = [

            self._validate_memory_record(
                memory
            )

            for memory in memories

        ]


        # ==================================
        # VALIDATED PAYLOAD
        # ==================================

        return {

            "success": True,

            "conversation_id": (
                conversation_id
            ),

            "current_message": (
                current_message
            ),

            "conversation_history": (
                validated_history
            ),

            "memory_context": (
                memory_context
            ),

            "retrieved_memories": (
                validated_memories
            ),

            "history_count": (
                len(validated_history)
            ),

            "memory_count": (
                len(validated_memories)
            )

        }
