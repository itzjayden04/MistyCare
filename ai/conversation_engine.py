
# ==========================================
# AISTYCARE - AI CONVERSATION ENGINE
# Section 9.2.1 - Conversation Engine Foundation
# ==========================================

import threading
import time
from collections import deque
from datetime import datetime, timezone

from monitoring.activity import activity
from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error
from ai.request_builder import AIRequestBuilder
from ai.response_processor import AIResponseProcessor
from ai.system_prompt import SystemPromptManager


class ConversationEngine:
    """
    Central orchestration component for AIstyCARE's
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
        clock=None,
        include_situational_context=True,
        action_guidance_provider=None,
        diagnostics_capacity=100,
    ):
        """
        Initialize the Conversation Engine.

        Parameters:
            ai_client: AI provider client.
            context_pipeline: Validated context pipeline.
            memory_service: Persistent memory service.
        """

        self.logger = setup_logger("AIstyCARE.ConversationEngine")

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

        # 2.8: situational context. ``clock`` returns an aware local datetime
        # and is injectable for testing.
        self.clock = clock if callable(clock) else (lambda: datetime.now().astimezone())
        self.include_situational_context = bool(include_situational_context)
        self.action_guidance_provider = action_guidance_provider if callable(action_guidance_provider) else None

        # 2.8: request/response diagnostics (metadata only, never text).
        if (
            not isinstance(diagnostics_capacity, int)
            or isinstance(diagnostics_capacity, bool)
            or diagnostics_capacity < 1
        ):
            raise ValueError("diagnostics_capacity must be a positive integer.")
        self._turn_diagnostics = deque(maxlen=diagnostics_capacity)
        self._diagnostics_lock = threading.Lock()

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
            "response_processor_available": self.response_processor is not None,
            "turn_diagnostics": self.get_diagnostics_summary()
        }

    # ==========================================
    # SITUATIONAL CONTEXT (2.8)
    # ==========================================

    @staticmethod
    def _part_of_day(hour):
        if 5 <= hour < 8:
            return "early morning"
        if 8 <= hour < 12:
            return "morning"
        if 12 <= hour < 17:
            return "afternoon"
        if 17 <= hour < 21:
            return "evening"
        return "night"

    def _situational_context(self):
        """Return fixed-format date/time context, or None if the clock fails."""
        if not self.include_situational_context:
            return None
        try:
            now = self.clock()
            if not isinstance(now, datetime):
                raise TypeError("Clock must return a datetime.")
            return {
                "date": now.strftime("%Y-%m-%d"),
                "local_time": now.strftime("%H:%M"),
                "weekday": ("Monday", "Tuesday", "Wednesday", "Thursday",
                            "Friday", "Saturday", "Sunday")[now.weekday()],
                "part_of_day": self._part_of_day(now.hour),
            }
        except Exception as exc:
            handle_error("ConversationEngine.Situation", exc)
            return None

    # ==========================================
    # TURN DIAGNOSTICS (2.8)
    # ==========================================

    def _record_turn(self, started, outcome, reason=None, provider_attempts=0,
                     usage=None, truncated=False, request=None):
        """Store bounded per-turn metadata. Message text is never recorded."""
        usage = usage if isinstance(usage, dict) else {}
        request = request if isinstance(request, dict) else {}
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "outcome": outcome,
            "reason": reason,
            "duration_ms": int((time.monotonic() - started) * 1000),
            "provider_attempts": provider_attempts,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "truncated": bool(truncated),
            "request_message_count": request.get("message_count"),
            "history_count": request.get("history_count"),
            "memory_context_included": request.get("memory_context_included"),
        }
        with self._diagnostics_lock:
            self._turn_diagnostics.append(entry)

    def get_turn_diagnostics(self, limit=20):
        """Return the most recent per-turn metadata records, newest first."""
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer.")
        with self._diagnostics_lock:
            records = list(self._turn_diagnostics)
        return [dict(item) for item in reversed(records)][:limit]

    def get_diagnostics_summary(self):
        """Aggregate the retained turn records."""
        with self._diagnostics_lock:
            records = list(self._turn_diagnostics)
        total = len(records)
        successes = [r for r in records if r["outcome"] == "SUCCESS"]
        failures = {}
        for record in records:
            if record["outcome"] != "SUCCESS":
                key = record["reason"] or "unknown"
                failures[key] = failures.get(key, 0) + 1
        durations = [r["duration_ms"] for r in successes]
        tokens = [r["total_tokens"] for r in successes if isinstance(r["total_tokens"], int)]
        return {
            "turns": total,
            "successful_turns": len(successes),
            "success_rate": round(len(successes) / total, 3) if total else None,
            "average_duration_ms": round(sum(durations) / len(durations)) if durations else None,
            "max_duration_ms": max(durations) if durations else None,
            "average_total_tokens": round(sum(tokens) / len(tokens)) if tokens else None,
            "retried_turns": sum(1 for r in records if (r["provider_attempts"] or 0) > 1),
            "failure_reasons": failures,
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

    @staticmethod
    def _context_summary(request_result):
        """Metadata describing what context went into a request (no text)."""
        request = request_result.get("request", {}) if isinstance(request_result, dict) else {}
        system_prompt = ""
        messages = request.get("messages") or []
        if messages and isinstance(messages[0], dict):
            system_prompt = messages[0].get("content") or ""
        return {
            "message_count": request.get("message_count"),
            "history_count": request.get("history_count"),
            "memory_context_included": request.get("memory_context_included"),
            "situational_context_included": "CURRENT SITUATION (" in system_prompt,
            "communication_style_included": "USER-SELECTED COMMUNICATION STYLE:" in system_prompt,
            "topic_preferences_included": "USER-SELECTED TOPIC PREFERENCES" in system_prompt,
        }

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
        The method performs no robot or speech actions. Every turn that
        reaches an initialized engine is recorded in the turn diagnostics.
        """
        started = time.monotonic()
        with activity.thinking("Chat message", current_message, source="chat"):
            result = self._process_message(current_message, conversation_id, self_reported_cue)
            if isinstance(result, dict):
                activity.result(result.get("response") or result.get("error"))
        if self.initialized and isinstance(result, dict):
            self._record_turn(
                started,
                outcome="SUCCESS" if result.get("success") is True else "FAILURE",
                reason=None if result.get("success") is True else (result.get("reason") or "unknown"),
                provider_attempts=result.get("provider_attempts", 0),
                usage=result.get("usage"),
                truncated=result.get("truncated", False),
                request=result.get("context_summary"),
            )
        return result

    def _process_message(self, current_message, conversation_id=None, self_reported_cue=None):
        """Implementation of :meth:`process_message`."""
        try:
            if not self.initialized:
                return {"success": False, "error": "ConversationEngine is not initialized."}
            if self.context_pipeline is None or self.memory_service is None:
                return {
                    "success": False,
                    "error": "Context pipeline and memory service dependencies are required."
                }
            if not isinstance(current_message, str) or not current_message.strip():
                return {"success": False, "reason": "invalid_input",
                        "error": "Current message must be a non-empty string."}
            if self_reported_cue is not None and (
                not isinstance(self_reported_cue, str)
                or self_reported_cue.strip().upper() not in AIRequestBuilder.SELF_REPORTED_CUE_GUIDANCE
            ):
                return {"success": False, "reason": "invalid_input",
                        "error": "Self-reported emotional cue is unsupported."}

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
                return {"success": False, "reason": "invalid_input",
                        "error": "Conversation ID must be a positive integer."}
            elif not self._conversation_exists(conversation_id):
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "reason": "conversation_not_found",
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
                    "reason": "context_failed",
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

            situation = self._situational_context()
            if situation is not None:
                context_result["situational_context"] = situation
                activity.step("Situation", f"It is {situation['weekday']} {situation['part_of_day']}, "
                                           f"{situation['local_time']}.")
            if self.action_guidance_provider is not None:
                try:
                    guidance = self.action_guidance_provider()
                    if guidance:
                        context_result["action_guidance"] = guidance
                        activity.step("Body and senses", "Told the AI what I can do and what I sense right now.",
                                      detail=guidance)
                except Exception:
                    pass

            request_result = self.request_builder.build_request(
                current_message=current_message,
                context_payload=context_result
            )
            optional_keys = ("communication_style", "topic_preferences", "situational_context", "action_guidance")
            if (
                (not isinstance(request_result, dict) or request_result.get("success") is not True)
                and any(key in context_result for key in optional_keys)
            ):
                # Optional personalization must never block a conversation:
                # retry once with only the core validated context.
                handle_error(
                    "ConversationEngine.Personalization",
                    RuntimeError("Optional context was rejected; continuing without it."),
                )
                for key in optional_keys:
                    context_result.pop(key, None)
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
                    "reason": "request_failed",
                    "error": "AI request could not be built."
                }

            summary = self._context_summary(request_result)
            used = [name for key, name in (("memory_context_included", "saved memories"),
                                           ("communication_style_included", "your communication style"),
                                           ("topic_preferences_included", "your topics")) if summary.get(key)]
            activity.step("Memory", f"Looked back at {summary.get('history_count') or 0} earlier messages"
                                    + (f" and used {', '.join(used)}." if used else "."))

            # Persist the user turn only after context validation succeeds, so it
            # is not duplicated in the context used for this request.
            self.memory_service.store_message(
                conversation_id=conversation_id,
                role="USER",
                content=current_message
            )

            asked_at = time.monotonic()
            activity.step("AI request", f"Sent {request_result['request']['message_count']} messages to the AI.")
            provider_result, provider_attempts = self._request_provider_with_recovery(
                request_result["request"]["messages"]
            )
            answer = provider_result if isinstance(provider_result, dict) else {}
            if answer.get("reasoning"):
                activity.step("AI reasoning", "The AI's own thinking before it answered.",
                              detail=answer["reasoning"], kind="reasoning")
            tokens = (answer.get("usage") or {}).get("total_tokens") if isinstance(answer.get("usage"), dict) else None
            activity.step("AI answer", (f"{answer.get('model') or 'The AI'} answered" if answer.get("success") is True
                                        else "The AI did not answer")
                          + f" in {time.monotonic() - asked_at:.1f} s"
                          + (f" using {tokens} tokens" if tokens else "")
                          + (f" after {provider_attempts} tries" if provider_attempts > 1 else "") + ".",
                          ok=answer.get("success") is True)
            processed = self.response_processor.process(provider_result)
            activity.step("Answer check", (
                "Safe to use" + (f"; adjusted: {', '.join(n.replace('_', ' ') for n in processed['notes'])}"
                                 if processed.get("notes") else "") + "."
            ) if processed.get("success") is True else f"Not used: {str(processed.get('reason')).replace('_', ' ')}.",
                ok=processed.get("success") is True)
            if processed.get("action"):
                activity.step("AI chose a move", str(processed["action"]).replace("_", " "))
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
                    "provider_attempts": provider_attempts,
                    "context_summary": self._context_summary(request_result)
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
                "action": processed.get("action"),
                "model": processed.get("model"),
                "finish_reason": processed.get("finish_reason"),
                "usage": processed.get("usage"),
                "persistence_warning": persistence_warning,
                "request_message_count": request_result["request"]["message_count"],
                "provider_attempts": provider_attempts,
                "context_summary": self._context_summary(request_result)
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
                "reason": "exception",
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

