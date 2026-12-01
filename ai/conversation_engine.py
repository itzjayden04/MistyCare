
# ==========================================
# MISTYCARE - AI CONVERSATION ENGINE
# Section 9.2.1 - Conversation Engine Foundation
# ==========================================

import time

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error
from ai.request_builder import AIRequestBuilder
from ai.response_processor import AIResponseProcessor
from ai.system_prompt import SystemPromptManager


class ConversationEngine:
    """
    Central orchestration component for MistyCare's
    AI conversational intelligence.

    Responsibilities:
    - Manage conversational AI components
    - Coordinate AI response generation
    - Integrate context and persistent memory
    - Manage conversation lifecycle
    """

    # Fixed, non-AI replies a caller may show or speak when a turn fails.
    # They are never persisted as assistant messages.
    FALLBACK_RETRY_LATER = (
        "Sorry, I'm having trouble thinking right now. "
        "Could you try again in a moment?"
    )
    FALLBACK_GENERIC = (
        "Sorry, I couldn't come up with a good answer to that. "
        "Could you try saying it another way?"
    )

    def __init__(
        self,
        ai_client=None,
        context_pipeline=None,
        memory_service=None,
        request_builder=None,
        response_processor=None,
        max_provider_attempts=2,
        retry_delay_seconds=0.5,
        communication_style_provider=None,
        topic_preference_provider=None,
    ):
        """
        Initialize the Conversation Engine.

        Parameters:
            ai_client: AI provider client.
            context_pipeline: Validated context pipeline.
            memory_service: Persistent memory service.
        """

        self.logger = setup_logger("MistyCare.ConversationEngine")

        self.ai_client = ai_client
        self.context_pipeline = context_pipeline
        self.memory_service = memory_service
        self.communication_style_provider = communication_style_provider
        self.topic_preference_provider = topic_preference_provider
        self.request_builder = request_builder or AIRequestBuilder(
            system_prompt_manager=SystemPromptManager()
        )
        self.response_processor = response_processor or AIResponseProcessor()
        if (
            not isinstance(max_provider_attempts, int)
            or isinstance(max_provider_attempts, bool)
            or max_provider_attempts < 1
        ):
            raise ValueError("max_provider_attempts must be a positive integer.")
        if (
            not isinstance(retry_delay_seconds, (int, float))
            or isinstance(retry_delay_seconds, bool)
            or retry_delay_seconds < 0
        ):
            raise ValueError("retry_delay_seconds must be a non-negative number.")
        self.max_provider_attempts = max_provider_attempts
        self.retry_delay_seconds = retry_delay_seconds

        self.initialized = False

        self.logger.info("ConversationEngine created.")

    # ==========================================
    # INITIALIZATION
    # ==========================================

    def initialize(self):
        """
        Initialize the Conversation Engine.

        Dependencies are injected externally to maintain
        modularity and testability.
        """

        try:
            if self.initialized:
                self.logger.warning(
                    "ConversationEngine is already initialized."
                )

                return {
                    "success": True,
                    "message": "ConversationEngine already initialized."
                }

            if self.ai_client is None:
                self.logger.error(
                    "AI client dependency is missing."
                )

                return {
                    "success": False,
                    "message": "AI client dependency is missing."
                }

            self.initialized = True

            self.logger.info(
                "ConversationEngine initialized successfully."
            )

            return {
                "success": True,
                "message": "ConversationEngine initialized successfully."
            }

        except Exception as exc:

            handle_error(
                "ConversationEngine",
                exc
            )

            return {
                "success": False,
                "message": "ConversationEngine initialization failed."
            }

    # ==========================================
    # STATUS
    # ==========================================

    def get_status(self):
        """
        Return the current Conversation Engine status.
        """

        return {
            "module": "ConversationEngine",
            "initialized": self.initialized,
            "ai_client_available": self.ai_client is not None,
            "context_pipeline_available": (
                self.context_pipeline is not None
            ),
            "memory_service_available": (
                self.memory_service is not None
            ),
            "communication_style_provider_available": callable(self.communication_style_provider),
            "topic_preference_provider_available": callable(self.topic_preference_provider),
            "request_builder_available": self.request_builder is not None,
            "response_processor_available": self.response_processor is not None
        }

    # ==========================================
    # MESSAGE PROCESSING
    # ==========================================

    @staticmethod
    def _is_retryable_provider_error(error):
        """Return whether a provider failure looks transient."""
        message = str(error or "").lower()
        if any(term in message for term in (
            "timeout", "timed out", "connection", "temporarily",
            "remote disconnected", "connection reset"
        )):
            return True
        for code in (408, 425, 429, 500, 502, 503, 504):
            if f"http {code}" in message:
                return True
        return False

    @classmethod
    def _is_retryable_provider_result(cls, result):
        """Prefer explicit provider retry metadata, with legacy fallback."""
        if not isinstance(result, dict):
            return False
        retryable = result.get("retryable")
        if isinstance(retryable, bool):
            return retryable
        return cls._is_retryable_provider_error(result.get("error"))

    def _request_provider_with_recovery(self, messages):
        """Retry transient provider errors a bounded number of times."""
        last_result = None
        for attempt in range(1, self.max_provider_attempts + 1):
            try:
                last_result = self.ai_client.generate_response(messages)
            except Exception as exc:
                error_type = type(exc).__name__
                last_result = {
                    "success": False,
                    "error": error_type,
                    "retryable": self._is_retryable_provider_error(error_type),
                }

            if isinstance(last_result, dict) and last_result.get("success") is True:
                return last_result, attempt

            if (
                attempt >= self.max_provider_attempts
                or not self._is_retryable_provider_result(last_result)
            ):
                return last_result, attempt

            delay = self.retry_delay_seconds * (2 ** (attempt - 1))
            self.logger.warning(
                "Transient AI provider failure; retrying attempt %s of %s after %.2f seconds.",
                attempt + 1,
                self.max_provider_attempts,
                delay
            )
            if delay:
                time.sleep(delay)

        return last_result, self.max_provider_attempts

    def _conversation_exists(self, conversation_id):
        """Return False only when the memory service confirms it is missing."""
        lookup = getattr(self.memory_service, "get_conversation", None)
        if not callable(lookup):
            return True
        return lookup(conversation_id) is not None

    def _discard_new_conversation(self, conversation_id):
        """Remove a conversation created by this turn that never got a message."""
        delete = getattr(self.memory_service, "delete_conversation", None)
        if not callable(delete):
            return
        try:
            delete(conversation_id)
        except Exception:
            handle_error(
                "ConversationEngine.Persistence",
                RuntimeError("Unused conversation could not be removed."),
            )

    def process_message(self, current_message, conversation_id=None, self_reported_cue=None):
        """Run one text turn through context, DeepSeek, processing and persistence.

        A new conversation is created when ``conversation_id`` is omitted.
        The method performs no robot or speech actions.
        """
        try:
            if not self.initialized:
                return {"success": False, "error": "ConversationEngine is not initialized."}
            if self.context_pipeline is None or self.memory_service is None:
                return {
                    "success": False,
                    "error": "Context pipeline and memory service dependencies are required."
                }
            if not isinstance(current_message, str) or not current_message.strip():
                return {"success": False, "error": "Current message must be a non-empty string."}
            if self_reported_cue is not None and (
                not isinstance(self_reported_cue, str)
                or self_reported_cue.strip().upper() not in AIRequestBuilder.SELF_REPORTED_CUE_GUIDANCE
            ):
                return {"success": False, "error": "Self-reported emotional cue is unsupported."}

            current_message = current_message.strip()
            created_conversation = False
            if conversation_id is None:
                conversation_id = self.memory_service.create_conversation(
                    title=current_message[:80]
                )
                created_conversation = True
            elif (
                not isinstance(conversation_id, int)
                or isinstance(conversation_id, bool)
                or conversation_id < 1
            ):
                return {"success": False, "error": "Conversation ID must be a positive integer."}
            elif not self._conversation_exists(conversation_id):
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "error": "Conversation was not found."
                }

            context_result = self.context_pipeline.prepare(
                conversation_id=conversation_id,
                current_message=current_message
            )
            if not isinstance(context_result, dict) or context_result.get("success") is not True:
                if created_conversation:
                    self._discard_new_conversation(conversation_id)
                    conversation_id = None
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "error": "Validated conversation context could not be prepared."
                }
            if self_reported_cue is not None:
                context_result["self_reported_cue"] = self_reported_cue.strip().upper()

            if callable(self.communication_style_provider):
                try:
                    communication_style = self.communication_style_provider()
                    if communication_style is not None:
                        context_result["communication_style"] = communication_style
                except Exception:
                    handle_error(
                        "ConversationEngine.Personalization",
                        RuntimeError("Communication style lookup failed."),
                    )

            if callable(self.topic_preference_provider):
                try:
                    topic_preferences = self.topic_preference_provider()
                    if topic_preferences is not None:
                        context_result["topic_preferences"] = topic_preferences
                except Exception:
                    handle_error(
                        "ConversationEngine.TopicPreferences",
                        RuntimeError("Topic preference lookup failed."),
                    )

            request_result = self.request_builder.build_request(
                current_message=current_message,
                context_payload=context_result
            )
            if not isinstance(request_result, dict) or request_result.get("success") is not True:
                if created_conversation:
                    self._discard_new_conversation(conversation_id)
                    conversation_id = None
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "error": "AI request could not be built."
                }

            # Persist the user turn only after context validation succeeds, so it
            # is not duplicated in the context used for this request.
            self.memory_service.store_message(
                conversation_id=conversation_id,
                role="USER",
                content=current_message
            )

            provider_result, provider_attempts = self._request_provider_with_recovery(
                request_result["request"]["messages"]
            )
            processed = self.response_processor.process(provider_result)
            if processed.get("success") is not True:
                retryable = (
                    processed.get("reason") == "provider_failure"
                    and self._is_retryable_provider_result(provider_result)
                )
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "response": None,
                    "error": processed.get("error", "AI response processing failed."),
                    "reason": processed.get("reason"),
                    "retryable": retryable,
                    "fallback_response": (
                        self.FALLBACK_RETRY_LATER
                        if processed.get("reason") == "provider_failure"
                        else self.FALLBACK_GENERIC
                    ),
                    "provider_attempts": provider_attempts
                }

            persistence_warning = None
            try:
                self.memory_service.store_message(
                    conversation_id=conversation_id,
                    role="ASSISTANT",
                    content=processed["response"]
                )
            except Exception as exc:
                persistence_warning = "Assistant response could not be saved."
                handle_error("ConversationEngine.Persistence", exc)

            result = {
                "success": True,
                "conversation_id": conversation_id,
                "response": processed["response"],
                "speech_text": processed.get("speech_text") or processed["response"],
                "truncated": processed.get("truncated", False),
                "processing_notes": processed.get("notes", []),
                "model": processed.get("model"),
                "finish_reason": processed.get("finish_reason"),
                "usage": processed.get("usage"),
                "persistence_warning": persistence_warning,
                "request_message_count": request_result["request"]["message_count"],
                "provider_attempts": provider_attempts
            }
            self.logger.info(
                "Conversation turn completed. Conversation ID: %s",
                conversation_id
            )
            return result

        except Exception as exc:
            handle_error("ConversationEngine", exc)
            return {
                "success": False,
                "conversation_id": conversation_id,
                "error": "Conversation turn failed."
            }

    # ==========================================
    # SHUTDOWN
    # ==========================================

    def shutdown(self):
        """
        Shut down the Conversation Engine.
        """

        try:
            if not self.initialized:
                self.logger.warning(
                    "ConversationEngine is not initialized."
                )

                return {
                    "success": True,
                    "message": "ConversationEngine is already stopped."
                }

            self.initialized = False

            self.logger.info(
                "ConversationEngine shut down successfully."
            )

            return {
                "success": True,
                "message": "ConversationEngine shut down successfully."
            }

        except Exception as exc:

            handle_error(
                "ConversationEngine",
                exc
            )

            return {
                "success": False,
                "message": "ConversationEngine shutdown failed."
            }

