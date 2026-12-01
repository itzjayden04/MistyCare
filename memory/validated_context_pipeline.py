
"""
MistyCare - Validated Conversation Pipeline

Combines conversation context preparation
and context payload validation into one service.
"""


from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error

from memory.conversation_context import (
    ConversationContextManager
)

from memory.context_validation import (
    ContextPayloadValidator
)


# ==========================================
# VALIDATED CONTEXT PIPELINE
# ==========================================

class ValidatedContextPipeline:

    """
    Prepares and validates conversation context.

    This pipeline does not communicate with an AI provider
    or Misty hardware.
    """

    def __init__(self):

        self.logger = setup_logger(
            "ValidatedContextPipeline"
        )

        self.context_manager = (
            ConversationContextManager()
        )

        self.validator = (
            ContextPayloadValidator()
        )


    # ==========================================
    # PREPARE VALIDATED CONTEXT
    # ==========================================

    def prepare(
        self,
        conversation_id,
        current_message,
        history_limit=10,
        memory_limit=5,
        memory_category=None
    ):

        """
        Prepare and validate a context payload.

        Returns:
            Validated payload on success.

            Structured failure result on error.
        """

        try:

            # ==================================
            # PREPARE CONTEXT
            # ==================================

            raw_payload = (

                self.context_manager
                .prepare_context(

                    conversation_id=(
                        conversation_id
                    ),

                    current_message=(
                        current_message
                    ),

                    history_limit=(
                        history_limit
                    ),

                    memory_limit=(
                        memory_limit
                    ),

                    memory_category=(
                        memory_category
                    )

                )

            )


            # ==================================
            # CHECK PREPARATION RESULT
            # ==================================

            if (

                not isinstance(
                    raw_payload,
                    dict
                )

                or raw_payload.get(
                    "success"
                ) is not True

            ):

                raise ValueError(

                    "Conversation context "
                    "preparation failed."

                )


            # ==================================
            # VALIDATE PAYLOAD
            # ==================================

            validated_payload = (

                self.validator
                .validate_payload(

                    raw_payload

                )

            )


            # ==================================
            # LOG SUCCESS
            # ==================================

            self.logger.info(

                "Validated context pipeline "
                "completed successfully. "
                "Conversation ID: %s",

                conversation_id

            )


            return validated_payload


        except Exception as error:

            handle_error(

                "ValidatedContextPipeline",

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


    # ==========================================
    # SERVICE STATUS
    # ==========================================

    def get_status(self):

        """
        Return basic pipeline status.
        """

        return {

            "module": (
                "ValidatedContextPipeline"
            ),

            "status": "HEALTHY",

            "context_manager": (
                "AVAILABLE"
            ),

            "validator": (
                "AVAILABLE"
            )

        }
