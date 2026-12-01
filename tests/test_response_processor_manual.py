# ==========================================
# MISTYCARE - AI RESPONSE PROCESSING TEST
# Roadmap 2.7.4 [Section 9.2.4]
# ==========================================
#
# Offline test: no live AI provider is called. A fake provider,
# context pipeline and memory service are used for the engine checks.

from ai.response_processor import AIResponseProcessor
from ai.conversation_engine import ConversationEngine


def ok(response, **extra):
    result = {"success": True, "model": "deepseek-test", "response": response}
    result.update(extra)
    return result


class FakeProvider:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def generate_response(self, messages):
        self.calls += 1
        return self.results.pop(0)


class FakePipeline:
    def prepare(self, conversation_id, current_message):
        return {"success": True, "history": [], "memory_context": ""}


class FakeMemory:
    def __init__(self):
        self.messages = []

    def create_conversation(self, title=None):
        return 1

    def store_message(self, conversation_id, role, content):
        self.messages.append((role, content))


def run_tests():

    print("\n==========================================")
    print("TEST: AI RESPONSE PROCESSING (2.7.4 / 9.2.4)")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1: Creation and configuration validation
    # ------------------------------------------

    print("[TEST 1] Creating AIResponseProcessor...")

    processor = AIResponseProcessor()
    assert processor.max_response_length == 12000

    for bad in (0, -5, True, "100", 1.5):
        try:
            AIResponseProcessor(max_response_length=bad)
            raise AssertionError(f"Invalid max length accepted: {bad!r}")
        except ValueError:
            pass

    try:
        AIResponseProcessor(min_truncation_ratio=0)
        raise AssertionError("Invalid truncation ratio accepted.")
    except ValueError:
        pass

    print("Creation and configuration validation passed.")

    # ------------------------------------------
    # TEST 2: Status
    # ------------------------------------------

    print("\n[TEST 2] Checking status...")

    status = processor.get_status()
    print(status)
    assert status["initialized"] is True
    assert status["statistics"]["processed"] == 0

    print("Status verification passed.")

    # ------------------------------------------
    # TEST 3: Valid response
    # ------------------------------------------

    print("\n[TEST 3] Processing a valid response...")

    result = processor.process(ok(
        "Hello! How are you today?",
        finish_reason="stop",
        usage={"prompt_tokens": 10, "completion_tokens": 7, "total_tokens": 17},
    ))
    print(result)
    assert result["success"] is True
    assert result["response"] == "Hello! How are you today?"
    assert result["speech_text"] == "Hello! How are you today?"
    assert result["model"] == "deepseek-test"
    assert result["finish_reason"] == "stop"
    assert result["usage"] == {"prompt_tokens": 10, "completion_tokens": 7, "total_tokens": 17}
    assert result["truncated"] is False
    assert result["notes"] == []

    print("Valid response passed.")

    # ------------------------------------------
    # TEST 4: Invalid provider results
    # ------------------------------------------

    print("\n[TEST 4] Rejecting invalid provider results...")

    cases = [
        (None, "invalid_structure"),
        ("text", "invalid_structure"),
        ({"success": False, "error": "HTTP 500"}, "provider_failure"),
        ({"success": "yes", "response": "Hi"}, "provider_failure"),
        (ok(None), "invalid_response"),
        (ok(123), "invalid_response"),
        (ok(""), "empty_response"),
        (ok("   \n\t  "), "empty_response"),
        (ok("​​"), "empty_response"),
    ]
    for provider_result, reason in cases:
        result = processor.process(provider_result)
        assert result["success"] is False, provider_result
        assert result["response"] is None
        assert result["reason"] == reason, (provider_result, result)
        assert "error" in result

    # Provider error text must never be forwarded to callers.
    failed = processor.process({"success": False, "error": "secret provider body"})
    assert "secret" not in str(failed)

    print("Invalid provider results passed.")

    # ------------------------------------------
    # TEST 5: Text cleaning
    # ------------------------------------------

    print("\n[TEST 5] Cleaning control and invisible characters...")

    dirty = "  Hello\x00 there​!\r\n\r\n\r\n\r\nHow‮ are you?   \x07 "
    result = processor.process(ok(dirty))
    print(repr(result["response"]), result["notes"])
    assert result["success"] is True
    assert result["response"] == "Hello there!\n\nHow are you?"
    assert "control_characters_removed" in result["notes"]

    # Normal Unicode (accents, CJK, emoji) is preserved.
    text = "Selamat pagi! Café ☕ 你好。"
    assert processor.process(ok(text))["response"] == text

    print("Text cleaning passed.")

    # ------------------------------------------
    # TEST 6: Speaker label removal
    # ------------------------------------------

    print("\n[TEST 6] Removing leading speaker labels...")

    for raw in ("Assistant: Good morning.", "MistyCare:Good morning.", "misty : Good morning."):
        result = processor.process(ok(raw))
        assert result["response"] == "Good morning.", result
        assert "speaker_label_removed" in result["notes"]

    # A label in the middle of a reply is ordinary text.
    result = processor.process(ok("Remember the note: Assistant: is a job title."))
    assert result["response"].startswith("Remember the note")

    print("Speaker label removal passed.")

    # ------------------------------------------
    # TEST 7: Internal context / system prompt echo
    # ------------------------------------------

    print("\n[TEST 7] Rejecting internal context echoes...")

    echo = processor.process(ok(
        "[Retrieved memory context]\nThe user likes tea."
    ))
    assert echo["success"] is False
    assert echo["reason"] == "internal_context_echo"

    leak = processor.process(ok(
        "PERSONALITY:\n- Friendly\nCOMMUNICATION STYLE:\n- Clear"
    ))
    assert leak["success"] is False
    assert leak["reason"] == "internal_context_echo"

    # Mentioning one phrase alone is allowed.
    single = processor.process(ok("Your personality: kind and curious!"))
    assert single["success"] is True

    print("Internal context echo handling passed.")

    # ------------------------------------------
    # TEST 8: Blocked finish reason
    # ------------------------------------------

    print("\n[TEST 8] Rejecting provider-blocked content...")

    blocked = processor.process(ok("Partial", finish_reason="content_filter"))
    assert blocked["success"] is False
    assert blocked["reason"] == "content_blocked"

    print("Blocked content handling passed.")

    # ------------------------------------------
    # TEST 9: Provider truncation (finish_reason = length)
    # ------------------------------------------

    print("\n[TEST 9] Handling provider truncation...")

    cut = processor.process(ok(
        "I enjoyed our chat today. Tomorrow we could talk about your gar",
        finish_reason="length",
    ))
    print(cut["response"], cut["notes"])
    assert cut["success"] is True
    assert cut["truncated"] is True
    assert cut["response"] == "I enjoyed our chat today."
    assert "provider_truncated" in cut["notes"]
    assert "trimmed_incomplete_sentence" in cut["notes"]

    # If trimming would discard too much, the partial text is kept.
    short = processor.process(ok("Yes. Then we can talk about many different things", finish_reason="length"))
    assert short["truncated"] is True
    assert short["response"].endswith("things")

    print("Provider truncation passed.")

    # ------------------------------------------
    # TEST 10: Length limit
    # ------------------------------------------

    print("\n[TEST 10] Enforcing the response length limit...")

    small = AIResponseProcessor(max_response_length=60)
    long_text = "This is the first sentence. This is the second sentence. This is the third one."
    result = small.process(ok(long_text))
    print(result["response"])
    assert result["success"] is True
    assert result["truncated"] is True
    assert "length_limited" in result["notes"]
    assert len(result["response"]) <= 60
    assert result["response"] == "This is the first sentence. This is the second sentence."

    no_sentences = small.process(ok("word " * 40))
    assert len(no_sentences["response"]) <= 60
    assert no_sentences["response"].endswith("…")

    print("Length limit passed.")

    # ------------------------------------------
    # TEST 11: Metadata allowlisting
    # ------------------------------------------

    print("\n[TEST 11] Allowlisting metadata...")

    result = processor.process({
        "success": True,
        "response": "Hi.",
        "model": "x" * 500,
        "finish_reason": {"nested": True},
        "usage": {"prompt_tokens": 5, "total_tokens": -1, "completion_tokens": True, "cost": 9},
        "raw": {"provider": "body"},
        "headers": {"authorization": "Bearer secret"},
    })
    assert result["success"] is True
    assert result["model"] is None
    assert result["finish_reason"] is None
    assert result["usage"] == {"prompt_tokens": 5}
    assert "raw" not in result and "headers" not in result
    assert "secret" not in str(result)

    assert processor.process(ok("Hi.", usage="bad"))["usage"] is None

    print("Metadata allowlisting passed.")

    # ------------------------------------------
    # TEST 12: Speech text
    # ------------------------------------------

    print("\n[TEST 12] Generating speech text...")

    markdown = (
        "## Tips for sleep\n"
        "Here are **three** ideas:\n"
        "1. Keep a *regular* bedtime\n"
        "- Avoid screens\n"
        "- Read [a calm book](https://example.com/book)\n"
        "```\ncode here\n```\n"
        "See https://example.com for more."
    )
    result = processor.process(ok(markdown))
    speech = result["speech_text"]
    print(speech)
    assert result["response"] == markdown  # display text keeps formatting
    for token in ("#", "*", "```", "http", "](", "code here"):
        assert token not in speech, token
    assert "Tips for sleep." in speech
    assert "Here are three ideas:" in speech
    assert "Keep a regular bedtime." in speech
    assert "Read a calm book." in speech
    assert "See the link for more." in speech

    print("Speech text passed.")

    # ------------------------------------------
    # TEST 13: Statistics
    # ------------------------------------------

    print("\n[TEST 13] Checking statistics...")

    stats = processor.get_status()["statistics"]
    print(stats)
    assert stats["processed"] > 0
    assert stats["rejected"] > 0
    assert stats["provider_failures"] >= 3
    assert stats["adjusted"] > 0

    print("Statistics passed.")

    # ------------------------------------------
    # TEST 14: Conversation engine integration
    # ------------------------------------------

    print("\n[TEST 14] Conversation engine integration...")

    memory = FakeMemory()
    provider = FakeProvider([
        ok("Assistant: **Hello** there!\x00", finish_reason="stop",
           usage={"total_tokens": 12}),
    ])
    engine = ConversationEngine(
        ai_client=provider,
        context_pipeline=FakePipeline(),
        memory_service=memory,
        retry_delay_seconds=0,
    )
    assert engine.initialize()["success"] is True

    result = engine.process_message("Hi Misty")
    print(result)
    assert result["success"] is True
    assert result["response"] == "**Hello** there!"
    assert result["speech_text"] == "Hello there!"
    assert result["truncated"] is False
    assert "speaker_label_removed" in result["processing_notes"]
    assert result["usage"] == {"total_tokens": 12}
    # The cleaned response is what gets persisted.
    assert memory.messages == [("USER", "Hi Misty"), ("ASSISTANT", "**Hello** there!")]

    # A rejected response is not persisted as an assistant message.
    memory.messages.clear()
    engine.ai_client = FakeProvider([ok("[Retrieved memory context]\nleak")])
    result = engine.process_message("Again", conversation_id=1)
    assert result["success"] is False
    assert result["reason"] == "internal_context_echo"
    assert ("ASSISTANT", "[Retrieved memory context]\nleak") not in memory.messages
    assert all(role == "USER" for role, _ in memory.messages)

    engine.shutdown()

    print("Conversation engine integration passed.")

    print("\nALL AI RESPONSE PROCESSING TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
