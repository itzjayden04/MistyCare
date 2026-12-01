
"""
MistyCare - Specialized Memory Repository Test

Tests:
1. Conversation creation
2. Message storage
3. Message retrieval
4. Conversation retrieval
5. Conversation status update
6. Conversation listing
7. Conversation deletion
8. Memory creation
9. Memory retrieval
10. Category retrieval
11. Memory update
12. Deactivation and reactivation
13. Memory deletion
"""

from memory import (
    ConversationRepository,
    MemoryRepository
)

from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.MemoryRepositoryTest")


# ==========================================
# INITIALIZATION
# ==========================================

conversation_repository = ConversationRepository()

memory_repository = MemoryRepository()


# ==========================================
# TEST 1 - CONVERSATION CREATION
# ==========================================

print("\n========== CONVERSATION CREATION ==========")

conversation_id = conversation_repository.create_conversation(
    title="MistyCare Repository Test"
)

assert conversation_id is not None

print(
    "Conversation ID:",
    conversation_id
)


# ==========================================
# TEST 2 - ADD MESSAGES
# ==========================================

print("\n========== MESSAGE CREATION ==========")

user_message_id = conversation_repository.add_message(

    conversation_id,

    "USER",

    "Hello MistyCare."

)

assistant_message_id = conversation_repository.add_message(

    conversation_id,

    "ASSISTANT",

    "Hello! How can I help you?"

)

assert user_message_id is not None

assert assistant_message_id is not None

print("Messages added successfully.")


# ==========================================
# TEST 3 - MESSAGE RETRIEVAL
# ==========================================

print("\n========== MESSAGE RETRIEVAL ==========")

messages = conversation_repository.get_messages(
    conversation_id
)

assert len(messages) == 2

assert messages[0]["role"] == "USER"

assert messages[1]["role"] == "ASSISTANT"

print("Messages retrieved successfully.")


# ==========================================
# TEST 4 - CONVERSATION RETRIEVAL
# ==========================================

print("\n========== CONVERSATION RETRIEVAL ==========")

conversation = conversation_repository.get_conversation(
    conversation_id
)

assert conversation is not None

assert conversation["title"] == "MistyCare Repository Test"

print("Conversation retrieved successfully.")


# ==========================================
# TEST 5 - STATUS UPDATE
# ==========================================

print("\n========== STATUS UPDATE ==========")

assert conversation_repository.update_status(

    conversation_id,

    "COMPLETED"

) is True

updated_conversation = conversation_repository.get_conversation(
    conversation_id
)

assert updated_conversation["status"] == "COMPLETED"

print("Conversation status updated.")


# ==========================================
# TEST 6 - CONVERSATION LIST
# ==========================================

print("\n========== CONVERSATION LIST ==========")

conversations = conversation_repository.get_all_conversations(
    limit=10
)

assert len(conversations) >= 1

print(
    "Retrieved conversations:",
    len(conversations)
)


# ==========================================
# TEST 7 - MEMORY CREATION
# ==========================================

print("\n========== MEMORY CREATION ==========")

memory_id = memory_repository.create_memory(

    content="Repository testing memory.",

    category="GENERAL",

    source="MANUAL_TEST"

)

assert memory_id is not None

print(
    "Memory ID:",
    memory_id
)


# ==========================================
# TEST 8 - MEMORY RETRIEVAL
# ==========================================

print("\n========== MEMORY RETRIEVAL ==========")

memory = memory_repository.get_memory(
    memory_id
)

assert memory is not None

assert memory["content"] == "Repository testing memory."

assert memory["is_active"] is True

print("Memory retrieved successfully.")


# ==========================================
# TEST 9 - CATEGORY RETRIEVAL
# ==========================================

print("\n========== CATEGORY RETRIEVAL ==========")

category_memories = memory_repository.get_by_category(
    "GENERAL"
)

assert any(
    item["id"] == memory_id
    for item in category_memories
)

print("Category retrieval successful.")


# ==========================================
# TEST 10 - MEMORY UPDATE
# ==========================================

print("\n========== MEMORY UPDATE ==========")

assert memory_repository.update_memory(

    memory_id,

    content="Updated repository testing memory.",

    category="TESTING"

) is True

updated_memory = memory_repository.get_memory(
    memory_id
)

assert updated_memory["content"] == "Updated repository testing memory."

assert updated_memory["category"] == "TESTING"

print("Memory updated successfully.")


# ==========================================
# TEST 11 - DEACTIVATION
# ==========================================

print("\n========== MEMORY DEACTIVATION ==========")

assert memory_repository.deactivate_memory(
    memory_id
) is True

deactivated_memory = memory_repository.get_memory(
    memory_id
)

assert deactivated_memory["is_active"] is False

active_memories = memory_repository.get_active_memories()

assert not any(
    item["id"] == memory_id
    for item in active_memories
)

print("Memory deactivated successfully.")


# ==========================================
# TEST 12 - REACTIVATION
# ==========================================

print("\n========== MEMORY REACTIVATION ==========")

assert memory_repository.reactivate_memory(
    memory_id
) is True

reactivated_memory = memory_repository.get_memory(
    memory_id
)

assert reactivated_memory["is_active"] is True

print("Memory reactivated successfully.")


# ==========================================
# TEST 13 - CONVERSATION DELETION
# ==========================================

print("\n========== CONVERSATION DELETION ==========")

assert conversation_repository.delete_conversation(
    conversation_id
) is True

assert conversation_repository.get_conversation(
    conversation_id
) is None

assert conversation_repository.get_messages(
    conversation_id
) == []

print("Conversation deleted successfully.")


# ==========================================
# TEST 14 - MEMORY DELETION
# ==========================================

print("\n========== MEMORY DELETION ==========")

assert memory_repository.delete_memory(
    memory_id
) is True

assert memory_repository.get_memory(
    memory_id
) is None

print("Memory deleted successfully.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Specialized memory repository tests completed successfully."
)

print("\nALL MEMORY REPOSITORY TESTS PASSED.")
