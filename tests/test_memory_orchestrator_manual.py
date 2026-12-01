
"""
MistyCare - Memory Orchestrator Manual Test

Tests memory retrieval and context assembly
through the unified orchestration service.
"""


from memory.repositories import MemoryRepository

from memory.memory_orchestrator import (
    MemoryOrchestrator
)


# ==========================================
# TEST SETUP
# ==========================================

repository = MemoryRepository()

orchestrator = MemoryOrchestrator()


test_memories = [

    {

        "content": (
            "The user enjoys classical music."
        ),

        "category": "HOBBY"

    },

    {

        "content": (
            "The user is developing MistyCare."
        ),

        "category": "PROJECT"

    },

    {

        "content": (
            "The user prefers modular Python code."
        ),

        "category": "PREFERENCE"

    }

]


created_memory_ids = []


# ==========================================
# CREATE TEST MEMORIES
# ==========================================

print("\nCreating test memories...")


for item in test_memories:

    memory_id = repository.create_memory(

        content=item["content"],

        category=item["category"],

        source="MANUAL_TEST"

    )

    created_memory_ids.append(
        memory_id
    )


print("Test memories created.")


# ==========================================
# TEST 1 - BASIC ORCHESTRATION
# ==========================================

print("\nTEST 1 - Basic orchestration")


result = orchestrator.prepare_context(

    query="classical music",

    limit=5

)


assert result["success"] is True

assert result["memory_count"] >= 1

assert isinstance(
    result["context"],
    str
)

assert len(result["context"]) > 0


print("Basic orchestration passed.")


# ==========================================
# TEST 2 - RETRIEVED MEMORY
# ==========================================

print("\nTEST 2 - Retrieved memory")


assert any(

    "classical music"

    in memory["content"].lower()

    for memory in result["memories"]

)


print("Retrieved memory passed.")


# ==========================================
# TEST 3 - CONTEXT ASSEMBLY
# ==========================================

print("\nTEST 3 - Context assembly")


assert (

    "classical music"

    in result["context"]

)


assert (

    "HOBBY"

    in result["context"]

)


print("Context assembly passed.")


# ==========================================
# TEST 4 - CATEGORY FILTERING
# ==========================================

print("\nTEST 4 - Category filtering")


result = orchestrator.prepare_context(

    query="classical music",

    category="HOBBY"

)


assert all(

    memory["category"] == "HOBBY"

    for memory in result["memories"]

)


print("Category filtering passed.")


# ==========================================
# TEST 5 - RESULT LIMIT
# ==========================================

print("\nTEST 5 - Result limit")


result = orchestrator.prepare_context(

    query="classical music",

    limit=1

)


assert result["memory_count"] <= 1


print("Result limit passed.")


# ==========================================
# TEST 6 - NO MATCH
# ==========================================

print("\nTEST 6 - No matching memories")


result = orchestrator.prepare_context(

    query="quantum spacecraft"

)


assert result["success"] is True

assert result["memory_count"] == 0

assert result["context"] == ""


print("No-match test passed.")


# ==========================================
# TEST 7 - CONTEXT LENGTH
# ==========================================

print("\nTEST 7 - Context length")


result = orchestrator.prepare_context(

    query="classical music",

    max_context_length=500

)


assert (

    result["context_length"]

    <= 500

)


print("Context length passed.")


# ==========================================
# TEST 8 - STATUS
# ==========================================

print("\nTEST 8 - Service status")


status = orchestrator.get_status()


assert (

    status["module"]

    == "MemoryOrchestrator"

)


assert (

    status["status"]

    == "HEALTHY"

)


assert (

    status["retrieval_service"]

    == "AVAILABLE"

)


assert (

    status["context_builder"]

    == "AVAILABLE"

)


print("Service status passed.")


# ==========================================
# CLEANUP
# ==========================================

print("\nCleaning up test memories...")


for memory_id in created_memory_ids:

    repository.delete_memory(
        memory_id
    )


print("Test memories cleaned up.")


# ==========================================
# FINAL RESULT
# ==========================================

print(
    "\nALL MEMORY ORCHESTRATOR "
    "TESTS PASSED."
)
