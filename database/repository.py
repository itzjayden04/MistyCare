
"""
AIstyCARE - Base Repository

Provides standardized CRUD operations
for SQLAlchemy database models.
"""

from typing import Type

from sqlalchemy.orm import Session

from database.models import ModelBase
from database.session_manager import transactional_session

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("AIstyCARE.Repository")


# ==========================================
# BASE REPOSITORY
# ==========================================

class BaseRepository:

    """
    Generic repository providing common
    database CRUD operations.
    """

    def __init__(self, model: Type[ModelBase]):

        """
        Initialize repository with a database model.
        """

        self.model = model

        logger.debug(
            "Repository initialized for model: %s",
            model.__name__
        )

    # --------------------------------------
    # CREATE
    # --------------------------------------

    def create(self, data: dict):

        """
        Create a new database record.

        Args:
            data: Dictionary containing model fields.

        Returns:
            Created database record.
        """

        try:

            with transactional_session() as session:

                record = self.model(**data)

                session.add(record)

                session.flush()

                session.refresh(record)

                # Detach the record before session closure
                session.expunge(record)

                logger.info(
                    "Record created in %s.",
                    self.model.__name__
                )

                return record

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise

    # --------------------------------------
    # READ BY ID
    # --------------------------------------

    def get_by_id(self, record_id: int):

        """
        Retrieve a record using its primary key.
        """

        try:

            with transactional_session() as session:

                record = session.get(
                    self.model,
                    record_id
                )

                if record is not None:

                    session.expunge(record)

                logger.debug(
                    "Record lookup completed for %s.",
                    self.model.__name__
                )

                return record

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise

    # --------------------------------------
    # READ ALL
    # --------------------------------------

    def get_all(self, limit: int = None):

        """
        Retrieve all records.

        Args:
            limit: Optional maximum number of records.

        Returns:
            List of database records.
        """

        try:

            with transactional_session() as session:

                query = session.query(
                    self.model
                )

                if limit is not None:

                    if (
                        not isinstance(limit, int)
                        or isinstance(limit, bool)
                        or limit <= 0
                    ):

                        raise ValueError(
                            "Limit must be a positive integer."
                        )

                    query = query.limit(limit)

                records = query.all()

                # Detach records before session closure
                for record in records:

                    session.expunge(record)

                logger.debug(
                    "Retrieved %s records from %s.",
                    len(records),
                    self.model.__name__
                )

                return records

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise

    # --------------------------------------
    # UPDATE
    # --------------------------------------

    def update(self, record_id: int, data: dict):

        """
        Update an existing database record.

        Args:
            record_id: Record primary key.
            data: Dictionary containing updated fields.

        Returns:
            Updated record or None if not found.
        """

        try:

            with transactional_session() as session:

                record = session.get(
                    self.model,
                    record_id
                )

                if record is None:

                    logger.warning(
                        "Record not found in %s.",
                        self.model.__name__
                    )

                    return None

                for key, value in data.items():

                    if hasattr(
                        self.model,
                        key
                    ):

                        setattr(
                            record,
                            key,
                            value
                        )

                session.flush()

                session.refresh(record)

                session.expunge(record)

                logger.info(
                    "Record updated in %s.",
                    self.model.__name__
                )

                return record

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise

    # --------------------------------------
    # DELETE
    # --------------------------------------

    def delete(self, record_id: int):

        """
        Delete a record using its primary key.

        Returns:
            True if deleted.
            False if record does not exist.
        """

        try:

            with transactional_session() as session:

                record = session.get(
                    self.model,
                    record_id
                )

                if record is None:

                    logger.warning(
                        "Record not found in %s.",
                        self.model.__name__
                    )

                    return False

                session.delete(record)

                logger.info(
                    "Record deleted from %s.",
                    self.model.__name__
                )

                return True

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise

    # --------------------------------------
    # COUNT
    # --------------------------------------

    def count(self):

        """
        Return the total number of records.
        """

        try:

            with transactional_session() as session:

                total = session.query(
                    self.model
                ).count()

                return total

        except Exception as error:

            handle_error(
                module_name="Repository",
                error=error
            )

            raise
