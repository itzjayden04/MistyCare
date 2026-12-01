
"""
MistyCare - Memory Validation Test

Tests:
1. Valid memory content
2. Empty content rejection
3. Content length limit
4. Category normalization
5. Category length limit
6. Source validation
7. Conversation title validation
8. Message content validation
9. Message role validation
10. Memory service integration
"""

from memory.validation import (
    validate_memory_content,
    validate_memory_category,
    validate_memory_source,
    validate_conversation_title,
    validate_message_content,
    validate_message_role,
    MAX_MEMORY_CONTENT_LENGTH,
    MAX_CATEGORY_LENGTH,
    MAX_SOURCE_LENGTH,
    MAX_CONVERSATION_TITLE_LENGTH,
    MAX_MESSAGE_LENGTH
)

from memory import MemoryService

from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.ValidationTest")


# ==========================================
# TEST 1 - VALID MEMORY CONTENT
# ==========================================

print("\n========== VALID MEMORY CONTENT ==========")

result = validate_memory_content(
    "MistyCare validation test."
)

assert result == "MistyCare validation test."

print("Valid memory content accepted.")


# ==========================================
# TEST 2 - EMPTY MEMORY CONTENT
# ==========================================

print("\n========== EMPTY CONTENT VALIDATION ==========")

invalid_content_values = [

    "",

    "   ",

    None,

    123

]

for value in invalid_content_values:

    try:

        validate_memory_content(
            value
        )

        raise AssertionError(
            f"Invalid content accepted: {value}"
        )

    except ValueError:

        print(
            "Rejected invalid content:",
            repr(value)
        )


# ==========================================
# TEST 3 - MEMORY LENGTH
# ==========================================

print("\n========== MEMORY LENGTH VALIDATION ==========")

valid_long_content = "A" * MAX_MEMORY_CONTENT_LENGTH

assert validate_memory_content(
    valid_long_content
) == valid_long_content

try:

    validate_memory_content(
        "A" * (MAX_MEMORY_CONTENT_LENGTH + 1)
    )

    raise AssertionError(
        "Oversized memory content accepted."
    )

except ValueError:

    print("Oversized memory content rejected.")


# ==========================================
# TEST 4 - CATEGORY NORMALIZATION
# ==========================================

print("\n========== CATEGORY NORMALIZATION ==========")

category = validate_memory_category(
    " general "
)

assert category == "GENERAL"

print("Category normalized successfully.")


# ==========================================
# TEST 5 - CATEGORY LENGTH
# ==========================================

print("\n========== CATEGORY LENGTH VALIDATION ==========")

try:

    validate_memory_category(
        "A" * (MAX_CATEGORY_LENGTH + 1)
    )

    raise AssertionError(
        "Oversized category accepted."
    )

except ValueError:

    print("Oversized category rejected.")


# ==========================================
# TEST 6 - SOURCE VALIDATION
# ==========================================

print("\n========== SOURCE VALIDATION ==========")

assert validate_memory_source(
    None
) is None

assert validate_memory_source(
    " MANUAL_TEST "
) == "MANUAL_TEST"

try:

    validate_memory_source(
        "A" * (MAX_SOURCE_LENGTH + 1)
    )

    raise AssertionError(
        "Oversized source accepted."
    )

except ValueError:

    print("Oversized source rejected.")


# ==========================================
# TEST 7 - CONVERSATION TITLE
# ==========================================

print("\n========== TITLE VALIDATION ==========")

assert validate_conversation_title(
    None
) is None

assert validate_conversation_title(
    " Test Conversation "
) == "Test Conversation"

try:

    validate_conversation_title(
        "A" * (MAX_CONVERSATION_TITLE_LENGTH + 1)
    )

    raise AssertionError(
        "Oversized title accepted."
    )

except ValueError:

    print("Oversized title rejected.")


# ==========================================
# TEST 8 - MESSAGE CONTENT
# ==========================================

print("\n========== MESSAGE VALIDATION ==========")

assert validate_message_content(
    "Hello MistyCare."
) == "Hello MistyCare."

try:

    validate_message_content(
        "A" * (MAX_MESSAGE_LENGTH + 1)
    )

    raise AssertionError(
        "Oversized message accepted."
    )

except ValueError:

    print("Oversized message rejected.")


# ==========================================
# TEST 9 - MESSAGE ROLE
# ==========================================

print("\n========== ROLE VALIDATION ==========")

assert validate_message_role(
    "user"
) == "USER"

assert validate_message_role(
    " assistant "
) == "ASSISTANT"

assert validate_message_role(
    "system"
) == "SYSTEM"

try:

    validate_message_role(
        "INVALID"
    )

    raise AssertionError(
        "Invalid role accepted."
    )

except ValueError:

    print("Invalid role rejected.")


# ==========================================
# TEST 10 - SERVICE INTEGRATION
# ==========================================

print("\n========== SERVICE VALIDATION ==========")

service = MemoryService()

memory_id = service.save_memory(

    content="Validation integration test.",

    category=" general ",

    source=" MANUAL_TEST "

)

assert memory_id is not None

memory = service.get_memory(
    memory_id
)

assert memory["content"] == "Validation integration test."

assert memory["category"] == "GENERAL"

assert memory["source"] == "MANUAL_TEST"


# ==========================================
# TEST 11 - SERVICE REJECTS INVALID MEMORY
# ==========================================

print("\n========== SERVICE INVALID INPUT ==========")

try:

    service.save_memory(
        content="",
        category="GENERAL"
    )

    raise AssertionError(
        "Service accepted invalid memory."
    )

except ValueError:

    print("Invalid memory rejected by service.")


# ==========================================
# TEST 12 - CLEANUP
# ==========================================

print("\n========== CLEANUP ==========")

assert service.delete_memory(
    memory_id
) is True

assert service.get_memory(
    memory_id
) is None

print("Test memory removed.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Memory validation tests completed successfully."
)

print("\nALL MEMORY VALIDATION TESTS PASSED.")
