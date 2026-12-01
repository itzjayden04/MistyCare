# ==========================================
# MISTYCARE - CONVERSATION PERSISTENCE INTEGRATION TEST
# Roadmap 2.7.5 [Section 9.2.5]
# ==========================================
#
# Uses the real MemoryService, ValidatedContextPipeline and SQLite
# database (set DATABASE_PATH to a scratch file to keep real data
# untouched). The AI provider is a fake: no live API is called.
# All conversations created here are deleted at the end.

from ai.conversation_engine import ConversationEngine
from memory.memory_service import MemoryService
from memory.validated_context_pipeline import ValidatedContextPipeline


class RecordingProvider:
    """Fake provider that records every request it receives."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def generate_response(self, messages):
        self.requests.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, dict):
            return reply
        return {"success": True, "model": "fake", "response": reply, "finish_reason": "stop"}


class FailingAssistantStore(MemoryService):
    """Memory service whose ASSISTANT writes fail, to test the warning path."""

    def store_message(self, conversation_id, role, content):
        if role == "ASSISTANT":
            raise RuntimeError("simulated database failure")
        return super().store_message(conversation_id, role, content)


def roles_and_text(memory, conversation_id):
    return [
        (message["role"], message["content"])
        for message in memory.get_conversation_history(conversation_id)
    ]


def make_engine(provider, memory):
    engine = ConversationEngine(
        ai_client=provider,
        context_pipeline=ValidatedContextPipeline(),
        memory_service=memory,
        retry_delay_seconds=0,
    )
    assert engine.initialize()["success"] is True
    return engine


def run_tests():

    print("\n==========================================")
    print("TEST: CONVERSATION PERSISTENCE (2.7.5 / 9.2.5)")
    print("==========================================\n")

    memory = MemoryService()
    created = []

    try:
        # ------------------------------------------
        # TEST 1: New conversation is created and both turns are saved
        # ------------------------------------------

        print("[TEST 1] First turn creates a conversation...")

        provider = RecordingProvider(["Assistant: Nice to meet you, Ali!"])
        engine = make_engine(provider, memory)

        result = engine.process_message("Hi, my name is Ali.")
        print(result)
        assert result["success"] is True
        conversation_id = result["conversation_id"]
        created.append(conversation_id)
        assert isinstance(conversation_id, int) and conversation_id > 0

        conversation = memory.get_conversation(conversation_id)
        assert conversation is not None
        assert conversation["title"] == "Hi, my name is Ali."

        stored = roles_and_text(memory, conversation_id)
        print(stored)
        # The cleaned reply (speaker label removed) is what is stored.
        assert stored == [
            ("USER", "Hi, my name is Ali."),
            ("ASSISTANT", "Nice to meet you, Ali!"),
        ]

        # The first request must not contain the current message twice.
        first_request = provider.requests[0]
        user_texts = [m["content"] for m in first_request if m["role"] == "user"]
        assert user_texts.count("Hi, my name is Ali.") == 1

        print("First turn persistence passed.")

        # ------------------------------------------
        # TEST 2: Follow-up turn sees the saved history
        # ------------------------------------------

        print("\n[TEST 2] Second turn uses persisted history...")

        provider.replies.append("You told me your name is Ali.")
        result = engine.process_message("What is my name?", conversation_id=conversation_id)
        assert result["success"] is True
        assert result["conversation_id"] == conversation_id

        second_request = provider.requests[1]
        contents = [(m["role"], m["content"]) for m in second_request]
        print(contents)
        assert ("user", "Hi, my name is Ali.") in contents
        assert ("assistant", "Nice to meet you, Ali!") in contents
        assert contents[-1] == ("user", "What is my name?")
        assert [c for c in contents if c == ("user", "What is my name?")] == [("user", "What is my name?")]

        stored = roles_and_text(memory, conversation_id)
        assert [role for role, _ in stored] == ["USER", "ASSISTANT", "USER", "ASSISTANT"]
        assert stored[-1] == ("ASSISTANT", "You told me your name is Ali.")

        print("History continuity passed.")

        # ------------------------------------------
        # TEST 3: Unknown conversation ID is rejected without writing
        # ------------------------------------------

        print("\n[TEST 3] Unknown conversation ID...")

        provider.replies.append("Should not be used.")
        calls_before = len(provider.requests)
        result = engine.process_message("Hello?", conversation_id=999999999)
        print(result)
        assert result["success"] is False
        assert len(provider.requests) == calls_before, "Provider must not be called."
        assert memory.get_conversation(999999999) is None

        for bad_id in (0, -1, True, "1", 1.0):
            result = engine.process_message("Hello?", conversation_id=bad_id)
            assert result["success"] is False, bad_id

        provider.replies.clear()
        print("Unknown conversation ID passed.")

        # ------------------------------------------
        # TEST 4: Rejected/failed AI reply is not saved as an assistant turn
        # ------------------------------------------

        print("\n[TEST 4] Failed AI reply is not persisted...")

        before = roles_and_text(memory, conversation_id)
        provider.replies.append({"success": False, "error": "HTTP 400", "retryable": False})
        result = engine.process_message("Tell me a story.", conversation_id=conversation_id)
        assert result["success"] is False
        after = roles_and_text(memory, conversation_id)
        new_rows = after[len(before):]
        print(new_rows)
        assert all(role == "USER" for role, _ in new_rows)
        assert ("USER", "Tell me a story.") in new_rows

        print("Failed reply handling passed.")

        # ------------------------------------------
        # TEST 5: Assistant save failure returns the reply with a warning
        # ------------------------------------------

        print("\n[TEST 5] Assistant persistence failure...")

        failing_memory = FailingAssistantStore()
        failing_engine = make_engine(RecordingProvider(["Here is your answer."]), failing_memory)
        result = failing_engine.process_message("Quick question.")
        created.append(result["conversation_id"])
        print(result)
        assert result["success"] is True
        assert result["response"] == "Here is your answer."
        assert result["persistence_warning"] == "Assistant response could not be saved."
        assert roles_and_text(memory, result["conversation_id"]) == [("USER", "Quick question.")]

        print("Persistence warning passed.")

        # ------------------------------------------
        # TEST 6: Context failure on a new conversation leaves no empty record
        # ------------------------------------------

        print("\n[TEST 6] Context failure does not leave orphan conversations...")

        class BrokenPipeline:
            def prepare(self, conversation_id, current_message):
                return {"success": False}

        listed_before = {c["id"] for c in memory.list_conversations()}
        broken = ConversationEngine(
            ai_client=RecordingProvider(["unused"]),
            context_pipeline=BrokenPipeline(),
            memory_service=memory,
            retry_delay_seconds=0,
        )
        broken.initialize()
        result = broken.process_message("Hello there.")
        assert result["success"] is False
        listed_after = {c["id"] for c in memory.list_conversations()}
        leftover = listed_after - listed_before
        created.extend(leftover)
        assert not leftover, f"Orphan conversation(s) left behind: {leftover}"

        print("Orphan conversation handling passed.")

        print("\nALL CONVERSATION PERSISTENCE TESTS PASSED.")

    finally:
        for conversation_id in created:
            try:
                memory.delete_conversation(conversation_id)
            except Exception:
                pass


if __name__ == "__main__":
    run_tests()
