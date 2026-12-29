
"""
AIstyCARE - Database Schema Test

Tests:
1. Schema registration
2. Conversation creation
3. Message creation
4. Conversation-message relationship
5. Memory entry creation
6. Memory retrieval
7. Cascading deletion
"""

from sqlalchemy import inspect

from database import (
    Base,
    engine,
    DatabaseManager,
    transactional_session,
    managed_session,
    Conversation,
    ConversationMessage,
    MemoryEntry
)

from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.SchemaTest")


# ==========================================
# TEST 1 - SCHEMA REGISTRATION
# ==========================================

print("\n========== SCHEMA REGISTRATION ==========")

expected_tables = [

    "mistycare_conversations",

    "mistycare_messages",

    "mistycare_memory_entries"

]

for table_name in expected_tables:

    assert table_name in Base.metadata.tables

    print(
        "Registered table:",
        table_name
    )


# ==========================================
# TEST 2 - DATABASE INITIALIZATION
# ==========================================

print("\n========== DATABASE INITIALIZATION ==========")

assert DatabaseManager.initialize() is True

print("Database initialization successful.")


# ==========================================
# TEST 3 - TABLE VERIFICATION
# ==========================================

print("\n========== TABLE VERIFICATION ==========")

database_inspector = inspect(engine)

for table_name in expected_tables:

    assert database_inspector.has_table(
        table_name
    )

    print(
        "Verified table:",
        table_name
    )


# ==========================================
# TEST 4 - CREATE CONVERSATION
# ==========================================

print("\n========== CONVERSATION CREATION ==========")

with transactional_session() as session:

    conversation = Conversation(
        title="AIstyCARE Schema Test",
        status="ACTIVE"
    )

    session.add(conversation)

    session.flush()

    conversation_id = conversation.id


assert conversation_id is not None

print(
    "Conversation ID:",
    conversation_id
)


# ==========================================
# TEST 5 - CREATE MESSAGES
# ==========================================

print("\n========== MESSAGE CREATION ==========")

with transactional_session() as session:

    user_message = ConversationMessage(

        conversation_id=conversation_id,

        role="USER",

        content="Hello AIstyCARE."

    )

    assistant_message = ConversationMessage(

        conversation_id=conversation_id,

        role="ASSISTANT",

        content="Hello! How can I help you today?"

    )

    session.add_all([

        user_message,

        assistant_message

    ])

    session.flush()

    user_message_id = user_message.id

    assistant_message_id = assistant_message.id


assert user_message_id is not None

assert assistant_message_id is not None

print("Messages created successfully.")


# ==========================================
# TEST 6 - RELATIONSHIP VERIFICATION
# ==========================================

print("\n========== RELATIONSHIP VERIFICATION ==========")

with managed_session() as session:

    retrieved_conversation = session.get(

        Conversation,

        conversation_id

    )

    assert retrieved_conversation is not None

    assert len(
        retrieved_conversation.messages
    ) == 2

    print(
        "Messages linked:",
        len(retrieved_conversation.messages)
    )


# ==========================================
# TEST 7 - MEMORY ENTRY CREATION
# ==========================================

print("\n========== MEMORY CREATION ==========")

with transactional_session() as session:

    memory = MemoryEntry(

        category="GENERAL",

        content="Schema test memory entry.",

        source="MANUAL_TEST",

        is_active=True

    )

    session.add(memory)

    session.flush()

    memory_id = memory.id


assert memory_id is not None

print(
    "Memory ID:",
    memory_id
)


# ==========================================
# TEST 8 - MEMORY RETRIEVAL
# ==========================================

print("\n========== MEMORY RETRIEVAL ==========")

with managed_session() as session:

    retrieved_memory = session.get(

        MemoryEntry,

        memory_id

    )

    assert retrieved_memory is not None

    assert retrieved_memory.content == "Schema test memory entry."

    assert retrieved_memory.category == "GENERAL"

    assert retrieved_memory.is_active is True

    print(
        "Memory retrieved successfully."
    )


# ==========================================
# TEST 9 - CASCADING DELETION
# ==========================================

print("\n========== CASCADING DELETION ==========")

with transactional_session() as session:

    conversation_to_delete = session.get(

        Conversation,

        conversation_id

    )

    assert conversation_to_delete is not None

    session.delete(
        conversation_to_delete
    )


# ==========================================
# TEST 10 - CASCADE VERIFICATION
# ==========================================

print("\n========== CASCADE VERIFICATION ==========")

with managed_session() as session:

    deleted_conversation = session.get(

        Conversation,

        conversation_id

    )

    deleted_user_message = session.get(

        ConversationMessage,

        user_message_id

    )

    deleted_assistant_message = session.get(

        ConversationMessage,

        assistant_message_id

    )

    assert deleted_conversation is None

    assert deleted_user_message is None

    assert deleted_assistant_message is None

    print(
        "Conversation and associated messages deleted."
    )


# ==========================================
# TEST 11 - MEMORY CLEANUP
# ==========================================

print("\n========== MEMORY CLEANUP ==========")

with transactional_session() as session:

    memory_to_delete = session.get(

        MemoryEntry,

        memory_id

    )

    assert memory_to_delete is not None

    session.delete(
        memory_to_delete
    )


# ==========================================
# TEST 12 - FINAL VERIFICATION
# ==========================================

print("\n========== FINAL VERIFICATION ==========")

with managed_session() as session:

    assert session.get(
        MemoryEntry,
        memory_id
    ) is None

    assert session.get(
        Conversation,
        conversation_id
    ) is None

print("Test records cleaned up successfully.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Database schema foundation test completed successfully."
)

print("\nALL DATABASE SCHEMA TESTS PASSED.")
