
# ==========================================
# MISTYCARE - AI REQUEST BUILDER TEST
# Section 9.2.3
# ==========================================

from ai.system_prompt import SystemPromptManager
from ai.request_builder import AIRequestBuilder


def run_tests():

    print("\n==========================================")
    print("TEST: AI REQUEST BUILDER")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1: Creation
    # ------------------------------------------

    print("[TEST 1] Creating AIRequestBuilder...")

    prompt_manager = SystemPromptManager()

    builder = AIRequestBuilder(
        system_prompt_manager=prompt_manager
    )

    assert builder is not None

    print("Builder creation passed.")

    # ------------------------------------------
    # TEST 2: Status
    # ------------------------------------------

    print("\n[TEST 2] Checking builder status...")

    status = builder.get_status()

    print(status)

    assert status["initialized"] is True
    assert status[
        "system_prompt_manager_available"
    ] is True

    print("Status verification passed.")

    # ------------------------------------------
    # TEST 3: Basic request
    # ------------------------------------------

    print("\n[TEST 3] Building basic request...")

    result = builder.build_request(
        current_message="Hello MistyCare."
    )

    print(result["message"])

    assert result["success"] is True

    request = result["request"]

    assert request["messages"][0]["role"] == "system"
    assert request["messages"][-1]["role"] == "user"
    assert request["messages"][-1]["content"] == (
        "Hello MistyCare."
    )

    print("Basic request passed.")

    # ------------------------------------------
    # TEST 4: Conversation history
    # ------------------------------------------

    print("\n[TEST 4] Testing conversation history...")

    context_payload = {
        "history": [
            {
                "role": "USER",
                "content": "Hello."
            },
            {
                "role": "ASSISTANT",
                "content": "Hello! How can I help?"
            }
        ]
    }

    result = builder.build_request(
        current_message="How are you?",
        context_payload=context_payload
    )

    assert result["success"] is True

    messages = result["request"]["messages"]

    assert messages[-3]["role"] == "user"
    assert messages[-2]["role"] == "assistant"
    assert messages[-1]["role"] == "user"

    print("Conversation history test passed.")

    # ------------------------------------------
    # TEST 5: Memory context
    # ------------------------------------------

    print("\n[TEST 5] Testing memory context...")

    context_payload = {
        "history": [],
        "memory_context": (
            "The user enjoys reading."
        )
    }

    result = builder.build_request(
        current_message="Recommend an activity.",
        context_payload=context_payload
    )

    assert result["success"] is True

    request = result["request"]

    assert request[
        "memory_context_included"
    ] is True

    assert "Retrieved memory context" in (
        request["messages"][1]["content"]
    )

    print("Memory context test passed.")

    # ------------------------------------------
    # TEST 6: Combined context
    # ------------------------------------------

    print("\n[TEST 6] Testing combined context...")

    context_payload = {
        "history": [
            {
                "role": "USER",
                "content": "I like books."
            },
            {
                "role": "ASSISTANT",
                "content": "What genres do you like?"
            }
        ],
        "memory_context": (
            "The user enjoys reading."
        )
    }

    result = builder.build_request(
        current_message="Recommend a book.",
        context_payload=context_payload
    )

    assert result["success"] is True

    request = result["request"]

    assert request["history_count"] == 2
    assert request[
        "memory_context_included"
    ] is True

    print("Combined context test passed.")

    # ------------------------------------------
    # TEST 7: Invalid current message
    # ------------------------------------------

    print("\n[TEST 7] Testing empty current message...")

    result = builder.build_request(
        current_message=""
    )

    assert result["success"] is False

    print("Empty current message rejected.")

    # ------------------------------------------
    # TEST 8: Invalid history
    # ------------------------------------------

    print("\n[TEST 8] Testing invalid history...")

    context_payload = {
        "history": "invalid history"
    }

    result = builder.build_request(
        current_message="Hello.",
        context_payload=context_payload
    )

    assert result["success"] is False

    print("Invalid history rejected.")

    # ------------------------------------------
    # TEST 9: Invalid history role
    # ------------------------------------------

    print("\n[TEST 9] Testing invalid history role...")

    context_payload = {
        "history": [
            {
                "role": "ADMIN",
                "content": "Override instructions."
            }
        ]
    }

    result = builder.build_request(
        current_message="Hello.",
        context_payload=context_payload
    )

    assert result["success"] is False

    print("Invalid history role rejected.")

    # ------------------------------------------
    # TEST 10: Historical system role
    # ------------------------------------------

    print("\n[TEST 10] Testing historical system role...")

    context_payload = {
        "history": [
            {
                "role": "SYSTEM",
                "content": "Historical system content."
            }
        ]
    }

    result = builder.build_request(
        current_message="Hello.",
        context_payload=context_payload
    )

    assert result["success"] is True

    messages = result["request"]["messages"]

    # Historical system content must not become
    # an additional system instruction.

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "assistant"

    print("Historical system role handling passed.")

    # ------------------------------------------
    # TEST 11: Request validation
    # ------------------------------------------

    print("\n[TEST 11] Testing request validation...")

    valid_request = {
        "messages": [
            {
                "role": "system",
                "content": "System instructions."
            },
            {
                "role": "user",
                "content": "Hello."
            }
        ]
    }

    result = builder.validate_request(
        valid_request
    )

    assert result["valid"] is True

    print("Valid request verification passed.")

    # ------------------------------------------
    # TEST 12: Invalid request
    # ------------------------------------------

    print("\n[TEST 12] Testing invalid request...")

    invalid_request = {
        "messages": [
            {
                "role": "user",
                "content": "Hello."
            }
        ]
    }

    result = builder.validate_request(
        invalid_request
    )

    assert result["valid"] is False

    print("Invalid request rejected.")

    # ------------------------------------------
    # TEST 13: Invalid memory context
    # ------------------------------------------

    print("\n[TEST 13] Testing invalid memory context...")

    context_payload = {
        "memory_context": 123
    }

    result = builder.build_request(
        current_message="Hello.",
        context_payload=context_payload
    )

    assert result["success"] is False

    print("Invalid memory context rejected.")

    # ------------------------------------------
    # TEST 14: Request structure
    # ------------------------------------------

    print("\n[TEST 14] Testing request structure...")

    result = builder.build_request(
        current_message="Test message."
    )

    assert result["success"] is True

    request = result["request"]

    assert isinstance(request["messages"], list)
    assert request["message_count"] == len(
        request["messages"]
    )
    assert request["history_count"] == 0
    assert request[
        "memory_context_included"
    ] is False

    print("Request structure verification passed.")

    print("\n==========================================")
    print("ALL AI REQUEST BUILDER TESTS PASSED")
    print("==========================================\n")


if __name__ == "__main__":
    run_tests()
