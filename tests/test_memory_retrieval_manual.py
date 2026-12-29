
"""
AIstyCARE - Memory Retrieval Manual Test

Tests keyword-based memory retrieval.
"""

from memory.repositories import MemoryRepository
from memory.retrieval import MemoryRetrievalService


# ==========================================
# TEST SETUP
# ==========================================

repository = MemoryRepository()

retrieval_service = MemoryRetrievalService()


test_memories = [

    {

        "content": (
            "The user enjoys listening to "
            "classical music."
        ),

        "category": "PREFERENCE"

    },

    {

        "content": (
            "The user is working on the "
            "AIstyCARE social robot project."
        ),

        "category": "PROJECT"

    },

    {

        "content": (
            "The user prefers Python programming "
            "with modular architecture."
        ),

        "category": "PREFERENCE"

    },

    {

        "content": (
            "The user likes classical music "
            "and piano performances."
        ),

        "category": "HOBBY"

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

    # create_memory() returns an integer ID
    created_memory_ids.append(memory_id)


print("Test memories created.")


# ==========================================
# TEST 1 - GENERAL SEARCH
# ==========================================

print("\nTEST 1 - General keyword search")


results = retrieval_service.search_memories(

    query="classical music",

    limit=5

)


assert len(results) >= 1


assert any(

    "classical music"

    in result["content"].lower()

    for result in results

)


print("General search passed.")


# ==========================================
# TEST 2 - RELEVANCE RANKING
# ==========================================

print("\nTEST 2 - Relevance ranking")


results = retrieval_service.search_memories(

    query="classical music piano",

    limit=5

)


assert len(results) >= 1


assert results[0]["relevance_score"] > 0


print("Relevance ranking passed.")


# ==========================================
# TEST 3 - CATEGORY FILTERING
# ==========================================

print("\nTEST 3 - Category filtering")


results = retrieval_service.search_memories(

    query="Python programming",

    category="PREFERENCE",

    limit=5

)


assert all(

    result["category"] == "PREFERENCE"

    for result in results

)


print("Category filtering passed.")


# ==========================================
# TEST 4 - RESULT LIMIT
# ==========================================

print("\nTEST 4 - Result limit")


results = retrieval_service.search_memories(

    query="classical music",

    limit=1

)


assert len(results) <= 1


print("Result limit passed.")


# ==========================================
# TEST 5 - NO MATCH
# ==========================================

print("\nTEST 5 - No matching memories")


results = retrieval_service.search_memories(

    query="quantum spacecraft"

)


assert len(results) == 0


print("No-match test passed.")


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

print("\nALL MEMORY RETRIEVAL TESTS PASSED.")
