
"""
MistyCare - Conversation Context Manual Test

Tests conversation history and persistent
memory context preparation.
"""


from memory.memory_service import MemoryService

from memory.repositories import MemoryRepository

from memory.conversation_context import (
    ConversationContextManager
)


# ==========================================
# TEST SETUP
# ==========================================

memory_service = MemoryService()

memory_repository = MemoryRepository()

context_manager = (
    ConversationContextManager()
)


created_memory_ids = []

conversation_id = None


# ==========================================
# CREATE TEST CONVERSATION
# ==========================================

print("\nCreating test conversation...")


conversation_id = (

    memory_service.create_conversation(

        title="Conversation Context Test"

    )

)


print("Test conversation created.")


# ==========================================
# CREATE TEST HISTORY
# ==========================================

print("\nCreating test conversation history...")


memory_service.store_message(

    conversation_id,

    "USER",

    "I enjoy classical music."

)


memory_service.store_message(

    conversation_id,

    "ASSISTANT",

    "That is a wonderful interest."

)


memory_service.store_message(

    conversation_id,

    "USER",

    "I also enjoy piano performances."

)


print("Test conversation history created.")


# ==========================================
# CREATE PERSISTENT MEMORY
# ==========================================

print("\nCreating test persistent memory...")


memory_id = (

    memory_repository.create_memory(

        content=(
            "The user enjoys classical music."
        ),

        category="HOBBY",

        source="MANUAL_TEST"

    )

)


created_memory_ids.append(
    memory_id
)


print("Test persistent memory created.")


# ==========================================
# TEST 1 - BASIC CONTEXT PREPARATION
# ==========================================

print("\nTEST 1 - Basic context preparation")


result = context_manager.prepare_context(

    conversation_id=conversation_id,

    current_message=(
        "Tell me more about classical music."
    )

)


assert result["success"] is True

assert (

    result["conversation_id"]

    == conversation_id

)


print("Basic context preparation passed.")


# ==========================================
# TEST 2 - CONVERSATION HISTORY
# ==========================================

print("\nTEST 2 - Conversation history")


assert (

    result["history_count"]

    >= 1

)


assert isinstance(

    result["conversation_history"],

    list

)


print("Conversation history passed.")


# ==========================================
# TEST 3 - HISTORY FORMAT
# ==========================================

print("\nTEST 3 - History format")


for message in result[
    "conversation_history"
]:

    assert "role" in message

    assert "content" in message

    assert message["role"] in {

        "USER",

        "ASSISTANT",

        "SYSTEM"

    }


print("History format passed.")


# ==========================================
# TEST 4 - MEMORY RETRIEVAL
# ==========================================

print("\nTEST 4 - Memory retrieval")


assert (

    result["memory_count"]

    >= 1

)


assert isinstance(

    result["retrieved_memories"],

    list

)


print("Memory retrieval passed.")


# ==========================================
# TEST 5 - MEMORY CONTEXT
# ==========================================

print("\nTEST 5 - Memory context")


assert (

    "classical music"

    in result["memory_context"]

)


print("Memory context passed.")


# ==========================================
# TEST 6 - CURRENT MESSAGE
# ==========================================

print("\nTEST 6 - Current message")


assert (

    result["current_message"]

    == "Tell me more about classical music."

)


print("Current message passed.")


# ==========================================
# TEST 7 - HISTORY LIMIT
# ==========================================

print("\nTEST 7 - History limit")


result_limited = (

    context_manager.prepare_context(

        conversation_id=conversation_id,

        current_message=(
            "classical music"
        ),

        history_limit=1

    )

)


assert (

    result_limited["history_count"]

    <= 1

)


print("History limit passed.")


# ==========================================
# TEST 8 - INVALID CONVERSATION ID
# ==========================================

print(
    "\nTEST 8 - Invalid conversation ID"
)


invalid_result = (

    context_manager.prepare_context(

        conversation_id=-1,

        current_message="Test"

    )

)


assert (

    invalid_result["success"]

    is False

)


print("Invalid conversation ID passed.")


# ==========================================
# TEST 9 - EMPTY CURRENT MESSAGE
# ==========================================

print(
    "\nTEST 9 - Empty current message"
)


invalid_result = (

    context_manager.prepare_context(

        conversation_id=conversation_id,

        current_message="   "

    )

)


assert (

    invalid_result["success"]

    is False

)


print("Empty message passed.")


# ==========================================
# CLEANUP
# ==========================================

print("\nCleaning up test data...")


for memory_id in created_memory_ids:

    memory_repository.delete_memory(

        memory_id

    )


memory_service.delete_conversation(

    conversation_id

)


print("Test data cleaned up.")


# ==========================================
# FINAL RESULT
# ==========================================

print(
    "\nALL CONVERSATION CONTEXT "
    "TESTS PASSED."
)
