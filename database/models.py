
"""
MistyCare - Database Model Foundation

Provides reusable base model functionality
for future database models.
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, DateTime

from database.database import Base


# ==========================================
# BASE MODEL
# ==========================================

class TimestampMixin:

    """
    Reusable timestamp fields for database models.

    Provides:
    - created_at
    - updated_at
    """

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )


# ==========================================
# COMMON MODEL BASE
# ==========================================

class ModelBase(Base):

    """
    Common base for MistyCare database models.

    Provides a primary key and timestamp fields.
    """

    __abstract__ = True

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )
