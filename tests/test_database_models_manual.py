
"""
AIstyCARE - Database Model Foundation Test

Tests:
1. Model inheritance
2. Primary key
3. Timestamp fields
4. Record creation
5. Record retrieval
6. Record deletion
7. Table cleanup verification
"""

from sqlalchemy import Column, String, inspect

from database import (
    Base,
    ModelBase,
    engine,
    SessionLocal
)

from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.ModelTest")


# ==========================================
# TEST MODEL
# ==========================================

class TestModel(ModelBase):

    """
    Temporary test model.

    Used only for database model testing.
    """

    __tablename__ = "mistycare_model_test"

    name = Column(
        String(100),
        nullable=False
    )


# ==========================================
# TEST 1 - MODEL STRUCTURE
# ==========================================

print("\n========== MODEL STRUCTURE ==========")

assert hasattr(TestModel, "id")
assert hasattr(TestModel, "created_at")
assert hasattr(TestModel, "updated_at")

print("Primary key and timestamp fields verified.")


# ==========================================
# TEST 2 - CREATE TEST TABLE
# ==========================================

print("\n========== TABLE CREATION ==========")

TestModel.__table__.create(
    bind=engine,
    checkfirst=True
)

assert inspect(engine).has_table(
    "mistycare_model_test"
)

print("Test table created successfully.")


# ==========================================
# TEST 3 - CREATE RECORD
# ==========================================

print("\n========== RECORD CREATION ==========")

session = SessionLocal()

try:

    test_record = TestModel(
        name="AIstyCARE Model Test"
    )

    session.add(test_record)

    session.commit()

    session.refresh(test_record)

    print("Record ID:", test_record.id)
    print("Record Name:", test_record.name)
    print("Created At:", test_record.created_at)
    print("Updated At:", test_record.updated_at)

    assert test_record.id is not None
    assert test_record.name == "AIstyCARE Model Test"
    assert test_record.created_at is not None
    assert test_record.updated_at is not None

    record_id = test_record.id

    print("Record creation successful.")

except Exception:

    session.rollback()

    raise

finally:

    session.close()


# ==========================================
# TEST 4 - RECORD RETRIEVAL
# ==========================================

print("\n========== RECORD RETRIEVAL ==========")

session = SessionLocal()

try:

    retrieved_record = session.get(
        TestModel,
        record_id
    )

    assert retrieved_record is not None

    assert retrieved_record.name == "AIstyCARE Model Test"

    print("Retrieved record:", retrieved_record.name)

    print("Record retrieval successful.")

finally:

    session.close()


# ==========================================
# TEST 5 - RECORD DELETION
# ==========================================

print("\n========== RECORD DELETION ==========")

session = SessionLocal()

try:

    record = session.get(
        TestModel,
        record_id
    )

    assert record is not None

    session.delete(record)

    session.commit()

    print("Record deleted successfully.")

except Exception:

    session.rollback()

    raise

finally:

    session.close()


# ==========================================
# TEST 6 - CLEANUP
# ==========================================

print("\n========== TEST CLEANUP ==========")

TestModel.__table__.drop(
    bind=engine,
    checkfirst=True
)

# Verify the physical database table was removed
table_exists = inspect(engine).has_table(
    "mistycare_model_test"
)

assert table_exists is False

print("Temporary database table removed successfully.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Database model foundation test completed successfully."
)

print("\nALL DATABASE MODEL TESTS PASSED.")
