
"""
MistyCare - Memory Service Test

Tests:
1. Service initialization
2. Conversation creation
3. Message storage
4. Conversation history
5. Conversation listing
6. Conversation status update
7. Memory saving
8. Memory retrieval
9. Category retrieval
10. Memory update
11. Memory deactivation
12. Memory reactivation
13. Memory deletion
14. Conversation deletion
15. Input validation
"""

from memory import MemoryService

from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.MemoryServiceTest")


# ==========================================
# INITIALIZATION
# ==========================================

print("\n========== INITIALIZATION ==========")

service = MemoryService()

print("Memory service initialized.")


# ==========================================
# TEST 1 - CREATE CONVERSATION
# ==========================================

print("\n========== CONVERSATION CREATION ==========")

conversation_id = service.create_conversation(
    "Memory Service Test"
)

assert conversation_id is not None

print(
    "Conversation ID:",
    conversation_id
)


# ==========================================
# TEST 2 - STORE MESSAGES
# ==========================================

print("\n========== MESSAGE STORAGE ==========")

user_message_id = service.store_message(

    conversation_id,

    "USER",

    "Hello MistyCare."

)

assistant_message_id = service.store_message(

    conversation_id,

    "ASSISTANT",

    "Hello! I am MistyCare."

)

assert user_message_id is not None

assert assistant_message_id is not None

print("Messages stored successfully.")


# ==========================================
# TEST 3 - RETRIEVE HISTORY
# ==========================================

print("\n========== CONVERSATION HISTORY ==========")

history = service.get_conversation_history(
    conversation_id
)

assert len(history) == 2

assert history[0]["role"] == "USER"

assert history[1]["role"] == "ASSISTANT"

print("History retrieved successfully.")


# ==========================================
# TEST 4 - RETRIEVE CONVERSATION
# ==========================================

print("\n========== CONVERSATION RETRIEVAL ==========")

conversation = service.get_conversation(
    conversation_id
)

assert conversation is not None

assert conversation["title"] == "Memory Service Test"

print("Conversation retrieved successfully.")


# ==========================================
# TEST 5 - LIST CONVERSATIONS
# ==========================================

print("\n========== CONVERSATION LIST ==========")

conversation_list = service.list_conversations(
    limit=10
)

assert len(conversation_list) >= 1

print("Conversation list retrieved.")


# ==========================================
# TEST 6 - UPDATE CONVERSATION STATUS
# ==========================================

print("\n========== STATUS UPDATE ==========")

assert service.update_conversation_status(

    conversation_id,

    "COMPLETED"

) is True

updated_conversation = service.get_conversation(
    conversation_id
)

assert updated_conversation["status"] == "COMPLETED"

print("Conversation status updated.")


# ==========================================
# TEST 7 - SAVE MEMORY
# ==========================================

print("\n========== MEMORY CREATION ==========")

memory_id = service.save_memory(

    content="Memory service testing entry.",

    category="GENERAL",

    source="MANUAL_TEST"

)

assert memory_id is not None

print(
    "Memory ID:",
    memory_id
)


# ==========================================
# TEST 8 - RETRIEVE MEMORY
# ==========================================

print("\n========== MEMORY RETRIEVAL ==========")

memory = service.get_memory(
    memory_id
)

assert memory is not None

assert memory["content"] == "Memory service testing entry."

assert memory["is_active"] is True

print("Memory retrieved successfully.")


# ==========================================
# TEST 9 - ACTIVE MEMORY RETRIEVAL
# ==========================================

print("\n========== ACTIVE MEMORY RETRIEVAL ==========")

active_memories = service.get_active_memories()

assert any(

    item["id"] == memory_id

    for item in active_memories

)

print("Active memories retrieved.")


# ==========================================
# TEST 10 - CATEGORY RETRIEVAL
# ==========================================

print("\n========== CATEGORY RETRIEVAL ==========")

category_memories = service.get_memories_by_category(
    "GENERAL"
)

assert any(

    item["id"] == memory_id

    for item in category_memories

)

print("Category retrieval successful.")


# ==========================================
# TEST 11 - UPDATE MEMORY
# ==========================================

print("\n========== MEMORY UPDATE ==========")

assert service.update_memory(

    memory_id,

    content="Updated memory service test entry.",

    category="TESTING"

) is True

updated_memory = service.get_memory(
    memory_id
)

assert updated_memory["content"] == "Updated memory service test entry."

assert updated_memory["category"] == "TESTING"

print("Memory updated successfully.")


# ==========================================
# TEST 12 - DEACTIVATE MEMORY
# ==========================================

print("\n========== MEMORY DEACTIVATION ==========")

assert service.deactivate_memory(
    memory_id
) is True

deactivated_memory = service.get_memory(
    memory_id
)

assert deactivated_memory["is_active"] is False

print("Memory deactivated successfully.")


# ==========================================
# TEST 13 - REACTIVATE MEMORY
# ==========================================

print("\n========== MEMORY REACTIVATION ==========")

assert service.reactivate_memory(
    memory_id
) is True

reactivated_memory = service.get_memory(
    memory_id
)

assert reactivated_memory["is_active"] is True

print("Memory reactivated successfully.")


# ==========================================
# TEST 14 - INPUT VALIDATION
# ==========================================

print("\n========== INPUT VALIDATION ==========")

try:

    service.save_memory(
        content="",
        category="GENERAL"
    )

    raise AssertionError(
        "Empty memory content should be rejected."
    )

except ValueError:

    print("Empty memory content rejected.")


try:

    service.store_message(

        conversation_id,

        "INVALID_ROLE",

        "Invalid message."

    )

    raise AssertionError(
        "Invalid role should be rejected."
    )

except ValueError:

    print("Invalid message role rejected.")


try:

    service.get_active_memories(
        limit=0
    )

    raise AssertionError(
        "Invalid limit should be rejected."
    )

except ValueError:

    print("Invalid retrieval limit rejected.")


# ==========================================
# TEST 15 - DELETE MEMORY
# ==========================================

print("\n========== MEMORY DELETION ==========")

assert service.delete_memory(
    memory_id
) is True

assert service.get_memory(
    memory_id
) is None

print("Memory deleted successfully.")


# ==========================================
# TEST 16 - DELETE CONVERSATION
# ==========================================

print("\n========== CONVERSATION DELETION ==========")

assert service.delete_conversation(
    conversation_id
) is True

assert service.get_conversation(
    conversation_id
) is None

assert service.get_conversation_history(
    conversation_id
) == []

print("Conversation deleted successfully.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Memory service tests completed successfully."
)

print("\nALL MEMORY SERVICE TESTS PASSED.")
