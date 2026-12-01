
"""
MistyCare - Database Session Manager

Provides standardized transactional database sessions
with automatic commit, rollback and closure.
"""

from contextlib import contextmanager

from database.database import SessionLocal

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("MistyCare.SessionManager")


# ==========================================
# TRANSACTIONAL SESSION
# ==========================================

@contextmanager
def transactional_session():

    """
    Provides a transactional database session.

    Behavior:
    - Creates a database session.
    - Commits automatically on successful completion.
    - Rolls back automatically if an exception occurs.
    - Closes the session in all cases.
    """

    session = SessionLocal()

    try:

        logger.debug(
            "Transactional database session started."
        )

        yield session

        session.commit()

        logger.debug(
            "Database transaction committed successfully."
        )

    except Exception as error:

        session.rollback()

        logger.error(
            "Database transaction rolled back."
        )

        handle_error(
            module_name="DatabaseSession",
            error=error
        )

        raise

    finally:

        session.close()

        logger.debug(
            "Transactional database session closed."
        )


# ==========================================
# READ-ONLY SESSION
# ==========================================

@contextmanager
def managed_session():

    """
    Provides a managed database session.

    Behavior:
    - Creates a database session.
    - Does not automatically commit.
    - Rolls back if an exception occurs.
    - Always closes the session.

    Suitable for queries and manually managed transactions.
    """

    session = SessionLocal()

    try:

        yield session

    except Exception as error:

        session.rollback()

        handle_error(
            module_name="DatabaseSession",
            error=error
        )

        raise

    finally:

        session.close()
