
"""
AIstyCARE - Context Validation Manual Test

Tests validation of unified context payloads.
"""


from memory.context_validation import (
    ContextPayloadValidator
)


# ==========================================
# TEST SETUP
# ==========================================

validator = ContextPayloadValidator()


valid_payload = {

    "success": True,

    "conversation_id": 1,

    "current_message": (
        "Tell me about classical music."
    ),

    "conversation_history": [

        {

            "role": "USER",

            "content": (
                "I enjoy classical music."
            )

        },

        {

            "role": "ASSISTANT",

            "content": (
                "That is a wonderful interest."
            )

        }

    ],

    "memory_context": (
        "Relevant stored memories about the user:\n"
        "1. [HOBBY] The user enjoys classical music."
    ),

    "retrieved_memories": [

        {

            "id": 1,

            "content": (
                "The user enjoys classical music."
            ),

            "category": "HOBBY",

            "source": "MANUAL_TEST"

        }

    ],

    "history_count": 2,

    "memory_count": 1

}


# ==========================================
# TEST 1 - VALID PAYLOAD
# ==========================================

print("\nTEST 1 - Valid payload")


validated = validator.validate_payload(

    valid_payload

)


assert validated["success"] is True

assert validated["conversation_id"] == 1


print("Valid payload passed.")


# ==========================================
# TEST 2 - HISTORY VALIDATION
# ==========================================

print("\nTEST 2 - History validation")


assert (

    validated["history_count"]

    == 2

)


assert all(

    message["role"] in {

        "USER",

        "ASSISTANT",

        "SYSTEM"

    }

    for message in (
        validated["conversation_history"]
    )

)


print("History validation passed.")


# ==========================================
# TEST 3 - MEMORY VALIDATION
# ==========================================

print("\nTEST 3 - Memory validation")


assert (

    validated["memory_count"]

    == 1

)


assert (

    validated["retrieved_memories"][0][
        "category"
    ]

    == "HOBBY"

)


print("Memory validation passed.")


# ==========================================
# TEST 4 - INVALID CONVERSATION ID
# ==========================================

print(
    "\nTEST 4 - Invalid conversation ID"
)


invalid_payload = {

    **valid_payload,

    "conversation_id": -1

}


try:

    validator.validate_payload(
        invalid_payload
    )

    raise AssertionError(
        "Invalid conversation ID accepted."
    )

except ValueError:

    print(
        "Invalid conversation ID rejected."
    )


# ==========================================
# TEST 5 - INVALID ROLE
# ==========================================

print("\nTEST 5 - Invalid role")


invalid_payload = {

    **valid_payload,

    "conversation_history": [

        {

            "role": "INVALID_ROLE",

            "content": "Test"

        }

    ]

}


try:

    validator.validate_payload(
        invalid_payload
    )

    raise AssertionError(
        "Invalid role accepted."
    )

except ValueError:

    print(
        "Invalid role rejected."
    )


# ==========================================
# TEST 6 - EMPTY MESSAGE
# ==========================================

print("\nTEST 6 - Empty message")


invalid_payload = {

    **valid_payload,

    "current_message": "   "

}


try:

    validator.validate_payload(
        invalid_payload
    )

    raise AssertionError(
        "Empty message accepted."
    )

except ValueError:

    print(
        "Empty message rejected."
    )


# ==========================================
# TEST 7 - INVALID MEMORY RECORD
# ==========================================

print(
    "\nTEST 7 - Invalid memory record"
)


invalid_payload = {

    **valid_payload,

    "retrieved_memories": [

        {

            "id": 0,

            "content": "Test memory",

            "category": "TEST",

            "source": "TEST"

        }

    ]

}


try:

    validator.validate_payload(
        invalid_payload
    )

    raise AssertionError(
        "Invalid memory ID accepted."
    )

except ValueError:

    print(
        "Invalid memory record rejected."
    )


# ==========================================
# TEST 8 - INVALID PAYLOAD TYPE
# ==========================================

print(
    "\nTEST 8 - Invalid payload type"
)


try:

    validator.validate_payload(
        "invalid"
    )

    raise AssertionError(
        "Invalid payload type accepted."
    )

except ValueError:

    print(
        "Invalid payload type rejected."
    )


# ==========================================
# FINAL RESULT
# ==========================================

print(
    "\nALL CONTEXT VALIDATION "
    "TESTS PASSED."
)
