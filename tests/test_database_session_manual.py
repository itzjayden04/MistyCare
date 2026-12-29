
"""
AIstyCARE - Database Session Management Test

Tests:
1. Transactional session creation
2. Automatic commit
3. Automatic rollback
4. Managed session
5. Session cleanup
"""

from sqlalchemy import Column, String

from database import (
    ModelBase,
    engine,
    transactional_session,
    managed_session
)

from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.SessionTest")


# ==========================================
# TEMPORARY TEST MODEL
# ==========================================

class SessionTestModel(ModelBase):

    """
    Temporary model used for session testing.
    """

    __tablename__ = "mistycare_session_test"

    name = Column(
        String(100),
        nullable=False
    )


# ==========================================
# TEST 1 - TABLE CREATION
# ==========================================

print("\n========== TABLE CREATION ==========")

SessionTestModel.__table__.create(
    bind=engine,
    checkfirst=True
)

print("Session test table created.")


# ==========================================
# TEST 2 - AUTOMATIC COMMIT
# ==========================================

print("\n========== AUTOMATIC COMMIT ==========")

with transactional_session() as session:

    record = SessionTestModel(
        name="Transaction Commit Test"
    )

    session.add(record)

print("Transaction committed automatically.")


# ==========================================
# TEST 3 - VERIFY COMMITTED RECORD
# ==========================================

print("\n========== COMMIT VERIFICATION ==========")

with managed_session() as session:

    record = session.query(
        SessionTestModel
    ).filter_by(
        name="Transaction Commit Test"
    ).first()

    assert record is not None

    print("Committed record verified.")


# ==========================================
# TEST 4 - AUTOMATIC ROLLBACK
# ==========================================

print("\n========== AUTOMATIC ROLLBACK ==========")

try:

    with transactional_session() as session:

        rollback_record = SessionTestModel(
            name="Transaction Rollback Test"
        )

        session.add(rollback_record)

        # Deliberately trigger an exception
        raise ValueError(
            "Simulated transaction failure."
        )

except ValueError:

    print("Expected test exception captured.")

print("Rollback test completed.")


# ==========================================
# TEST 5 - VERIFY ROLLBACK
# ==========================================

print("\n========== ROLLBACK VERIFICATION ==========")

with managed_session() as session:

    rollback_record = session.query(
        SessionTestModel
    ).filter_by(
        name="Transaction Rollback Test"
    ).first()

    assert rollback_record is None

    print("Rollback verified successfully.")


# ==========================================
# TEST 6 - MANAGED SESSION
# ==========================================

print("\n========== MANAGED SESSION ==========")

with managed_session() as session:

    record_count = session.query(
        SessionTestModel
    ).count()

    assert record_count >= 1

    print("Record count:", record_count)

    print("Managed session test passed.")


# ==========================================
# TEST 7 - CLEANUP
# ==========================================

print("\n========== CLEANUP ==========")

SessionTestModel.__table__.drop(
    bind=engine,
    checkfirst=True
)

assert not engine.dialect.has_table(
    engine.connect(),
    "mistycare_session_test"
)

print("Temporary test table removed.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Database session management test completed successfully."
)

print("\nALL DATABASE SESSION TESTS PASSED.")
