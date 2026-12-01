
"""
MistyCare - Memory Context Builder Manual Test

Tests memory context formatting and limits.
"""


from memory.context_builder import (
    MemoryContextBuilder
)


# ==========================================
# TEST SETUP
# ==========================================

builder = MemoryContextBuilder()


test_memories = [

    {

        "id": 1,

        "content": (
            "The user enjoys classical music."
        ),

        "category": "HOBBY"

    },

    {

        "id": 2,

        "content": (
            "The user is developing MistyCare."
        ),

        "category": "PROJECT"

    },

    {

        "id": 3,

        "content": (
            "The user prefers modular Python code."
        ),

        "category": "PREFERENCE"

    }

]


# ==========================================
# TEST 1 - BASIC CONTEXT GENERATION
# ==========================================

print("\nTEST 1 - Basic context generation")


context = builder.build_context(

    test_memories

)


assert isinstance(context, str)

assert len(context) > 0

assert (
    "Relevant stored memories"
    in context
)


print("Basic context generation passed.")


# ==========================================
# TEST 2 - MEMORY CONTENT
# ==========================================

print("\nTEST 2 - Memory content inclusion")


assert (

    "classical music"

    in context

)


assert (

    "developing MistyCare"

    in context

)


assert (

    "modular Python code"

    in context

)


print("Memory content inclusion passed.")


# ==========================================
# TEST 3 - CATEGORY LABELS
# ==========================================

print("\nTEST 3 - Category labels")


assert "[HOBBY]" in context

assert "[PROJECT]" in context

assert "[PREFERENCE]" in context


print("Category labels passed.")


# ==========================================
# TEST 4 - EMPTY MEMORY LIST
# ==========================================

print("\nTEST 4 - Empty memory list")


context = builder.build_context(

    []

)


assert context == ""


print("Empty memory list passed.")


# ==========================================
# TEST 5 - CONTEXT LENGTH LIMIT
# ==========================================

print("\nTEST 5 - Context length limit")


large_memories = [

    {

        "content": (
            "A" * 1000
        ),

        "category": "TEST"

    }

    for _ in range(10)

]


context = builder.build_context(

    large_memories,

    max_length=500

)


assert len(context) <= 500


print("Context length limit passed.")


# ==========================================
# TEST 6 - INVALID INPUT
# ==========================================

print("\nTEST 6 - Invalid input")


context = builder.build_context(

    "invalid input"

)


assert context == ""


print("Invalid input handling passed.")


# ==========================================
# TEST 7 - INVALID LENGTH
# ==========================================

print("\nTEST 7 - Invalid length")


context = builder.build_context(

    test_memories,

    max_length=0

)


assert context == ""


print("Invalid length handling passed.")


# ==========================================
# FINAL RESULT
# ==========================================

print(
    "\nALL MEMORY CONTEXT BUILDER "
    "TESTS PASSED."
)
