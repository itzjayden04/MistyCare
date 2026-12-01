
"""
MistyCare - Validated Context Pipeline Manual Test

Tests end-to-end context preparation
and validation through the unified pipeline.
"""


from memory.memory_service import (
    MemoryService
)

from memory.repositories import (
    MemoryRepository
)

from memory.validated_context_pipeline import (
    ValidatedContextPipeline
)


# ==========================================
# TEST SETUP
# ==========================================

memory_service = MemoryService()

memory_repository = MemoryRepository()

pipeline = ValidatedContextPipeline()


conversation_id = None

created_memory_ids = []


# ==========================================
# CREATE TEST CONVERSATION
# ==========================================

print("\nCreating test conversation...")


conversation_id = (

    memory_service.create_conversation(

        title="Validated Pipeline Test"

    )

)


memory_service.store_message(

    conversation_id,

    "USER",

    "I enjoy classical music."

)


memory_service.store_message(

    conversation_id,

    "ASSISTANT",

    "I can discuss classical music with you."

)


print("Test conversation created.")


# ==========================================
# CREATE TEST MEMORY
# ==========================================

print("\nCreating test memory...")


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


print("Test memory created.")


# ==========================================
# TEST 1 - PIPELINE PREPARATION
# ==========================================

print("\nTEST 1 - Pipeline preparation")


result = pipeline.prepare(

    conversation_id=conversation_id,

    current_message=(
        "Tell me about classical music."
    )

)


assert result["success"] is True

assert (

    result["conversation_id"]

    == conversation_id

)


print("Pipeline preparation passed.")


# ==========================================
# TEST 2 - VALIDATED PAYLOAD
# ==========================================

print("\nTEST 2 - Validated payload")


assert isinstance(

    result["conversation_history"],

    list

)


assert isinstance(

    result["retrieved_memories"],

    list

)


assert isinstance(

    result["memory_context"],

    str

)


print("Validated payload passed.")


# ==========================================
# TEST 3 - HISTORY
# ==========================================

print("\nTEST 3 - Conversation history")


assert (

    result["history_count"]

    >= 1

)


assert all(

    message["role"] in {

        "USER",

        "ASSISTANT",

        "SYSTEM"

    }

    for message in (
        result["conversation_history"]
    )

)


print("Conversation history passed.")


# ==========================================
# TEST 4 - MEMORY CONTEXT
# ==========================================

print("\nTEST 4 - Memory context")


assert (

    "classical music"

    in result["memory_context"]

)


print("Memory context passed.")


# ==========================================
# TEST 5 - INVALID INPUT
# ==========================================

print("\nTEST 5 - Invalid input")


invalid_result = pipeline.prepare(

    conversation_id=-1,

    current_message="Test"

)


assert (

    invalid_result["success"]

    is False

)


print("Invalid input passed.")


# ==========================================
# TEST 6 - PIPELINE STATUS
# ==========================================

print("\nTEST 6 - Pipeline status")


status = pipeline.get_status()


assert (

    status["module"]

    == "ValidatedContextPipeline"

)


assert (

    status["status"]

    == "HEALTHY"

)


assert (

    status["context_manager"]

    == "AVAILABLE"

)


assert (

    status["validator"]

    == "AVAILABLE"

)


print("Pipeline status passed.")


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
    "\nALL VALIDATED CONTEXT PIPELINE "
    "TESTS PASSED."
)
