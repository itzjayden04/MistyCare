
"""
MistyCare - Repository Layer Test

Tests:
1. Repository initialization
2. Record creation
3. Record retrieval
4. Retrieve all records
5. Record update
6. Record deletion
7. Record counting
8. Invalid limit validation
9. Missing record handling
10. Cleanup
"""

from sqlalchemy import Column, String, inspect

from database import (
    ModelBase,
    engine,
    BaseRepository
)

from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.RepositoryTest")


# ==========================================
# TEST MODEL
# ==========================================

class RepositoryTestModel(ModelBase):

    """
    Temporary model for repository testing.
    """

    __tablename__ = "mistycare_repository_test"

    name = Column(
        String(100),
        nullable=False
    )

    description = Column(
        String(200),
        nullable=True
    )


# ==========================================
# TEST 1 - TABLE CREATION
# ==========================================

print("\n========== TABLE CREATION ==========")

RepositoryTestModel.__table__.create(
    bind=engine,
    checkfirst=True
)

assert inspect(engine).has_table(
    "mistycare_repository_test"
)

print("Test table created successfully.")


# ==========================================
# TEST 2 - REPOSITORY INITIALIZATION
# ==========================================

print("\n========== REPOSITORY INITIALIZATION ==========")

repository = BaseRepository(
    RepositoryTestModel
)

assert repository.model == RepositoryTestModel

print("Repository initialized successfully.")


# ==========================================
# TEST 3 - RECORD CREATION
# ==========================================

print("\n========== RECORD CREATION ==========")

created_record = repository.create({

    "name": "MistyCare Repository Test",

    "description": "Initial test record"

})

assert created_record.id is not None

assert created_record.name == "MistyCare Repository Test"

record_id = created_record.id

print("Record ID:", record_id)

print("Record created successfully.")


# ==========================================
# TEST 4 - RECORD RETRIEVAL
# ==========================================

print("\n========== RECORD RETRIEVAL ==========")

retrieved_record = repository.get_by_id(
    record_id
)

assert retrieved_record is not None

assert retrieved_record.name == "MistyCare Repository Test"

print("Record retrieved successfully.")


# ==========================================
# TEST 5 - RETRIEVE ALL RECORDS
# ==========================================

print("\n========== RETRIEVE ALL RECORDS ==========")

records = repository.get_all()

assert len(records) >= 1

print("Retrieved records:", len(records))


# ==========================================
# TEST 6 - LIMIT VALIDATION
# ==========================================

print("\n========== LIMIT VALIDATION ==========")

limited_records = repository.get_all(
    limit=1
)

assert len(limited_records) <= 1

print("Limited retrieval verified.")


try:

    repository.get_all(
        limit=0
    )

    raise AssertionError(
        "Invalid limit was not rejected."
    )

except ValueError:

    print("Invalid limit rejected successfully.")


# ==========================================
# TEST 7 - RECORD UPDATE
# ==========================================

print("\n========== RECORD UPDATE ==========")

updated_record = repository.update(

    record_id,

    {

        "name": "Updated MistyCare Record",

        "description": "Updated test description"

    }

)

assert updated_record is not None

assert updated_record.name == "Updated MistyCare Record"

assert updated_record.description == "Updated test description"

print("Record updated successfully.")


# ==========================================
# TEST 8 - RECORD COUNT
# ==========================================

print("\n========== RECORD COUNT ==========")

record_count = repository.count()

assert record_count >= 1

print("Record count:", record_count)


# ==========================================
# TEST 9 - NON-EXISTENT RECORD
# ==========================================

print("\n========== MISSING RECORD TEST ==========")

missing_record = repository.get_by_id(
    999999
)

assert missing_record is None

missing_update = repository.update(

    999999,

    {

        "name": "Non-existent record"

    }

)

assert missing_update is None

missing_delete = repository.delete(
    999999
)

assert missing_delete is False

print("Missing record handling verified.")


# ==========================================
# TEST 10 - RECORD DELETION
# ==========================================

print("\n========== RECORD DELETION ==========")

delete_result = repository.delete(
    record_id
)

assert delete_result is True

deleted_record = repository.get_by_id(
    record_id
)

assert deleted_record is None

print("Record deleted successfully.")


# ==========================================
# TEST 11 - CLEANUP
# ==========================================

print("\n========== CLEANUP ==========")

RepositoryTestModel.__table__.drop(
    bind=engine,
    checkfirst=True
)

assert not inspect(engine).has_table(
    "mistycare_repository_test"
)

print("Temporary test table removed.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Database repository test completed successfully."
)

print("\nALL DATABASE REPOSITORY TESTS PASSED.")
