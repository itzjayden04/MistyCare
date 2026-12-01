
"""
MistyCare - Database Infrastructure

Provides:
- SQLAlchemy database engine
- Session management
- Declarative base
- SQLite configuration
- Database connection diagnostics
"""

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

from monitoring.logger import setup_logger
from monitoring.health_check import report_health
from monitoring.error_handler import handle_error

from config import Config


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("MistyCare.Database")


# ==========================================
# DATABASE BASE
# ==========================================

Base = declarative_base()


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

DATABASE_URL = f"sqlite:///{Config.DATABASE_PATH}"

engine = create_engine(
    DATABASE_URL,
    connect_args={
        "check_same_thread": False
    },
    echo=False
)


# ==========================================
# SQLITE CONNECTION CONFIGURATION
# ==========================================

@event.listens_for(engine, "connect")
def configure_sqlite_connection(
    connection,
    connection_record
):

    """
    Configure SQLite connection settings.
    """

    cursor = connection.cursor()

    # Enable foreign key constraints
    cursor.execute("PRAGMA foreign_keys=ON")

    cursor.close()


# ==========================================
# SESSION FACTORY
# ==========================================

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


# ==========================================
# DATABASE MANAGER
# ==========================================

class DatabaseManager:

    """
    Central database management class.
    """

    # --------------------------------------
    # INITIALIZATION
    # --------------------------------------

    @staticmethod
    def initialize():

        """
        Initialize the database infrastructure.
        """

        try:

            # Create all registered tables
            Base.metadata.create_all(
                bind=engine
            )

            # Verify database connection
            with engine.connect() as connection:

                connection.exec_driver_sql(
                    "SELECT 1"
                )

            report_health(
                module_name="Database",
                status="HEALTHY",
                message="Database initialized successfully."
            )

            logger.info(
                "Database initialized successfully."
            )

            return True

        except Exception as error:

            handle_error(
                module_name="Database",
                error=error
            )

            report_health(
                module_name="Database",
                status="UNHEALTHY",
                message="Database initialization failed."
            )

            return False

    # --------------------------------------
    # SESSION MANAGEMENT
    # --------------------------------------

    @staticmethod
    def get_session():

        """
        Create and return a database session.
        """

        try:

            session = SessionLocal()

            logger.debug(
                "Database session created."
            )

            return session

        except Exception as error:

            handle_error(
                module_name="Database",
                error=error
            )

            raise

    # --------------------------------------
    # CONNECTION VERIFICATION
    # --------------------------------------

    @staticmethod
    def check_connection():

        """
        Verify that the database is accessible.
        """

        try:

            with engine.connect() as connection:

                result = connection.exec_driver_sql(
                    "SELECT 1"
                )

                value = result.scalar()

            if value == 1:

                logger.info(
                    "Database connection verified."
                )

                return True

            return False

        except Exception as error:

            handle_error(
                module_name="Database",
                error=error
            )

            return False

    # --------------------------------------
    # DATABASE INFORMATION
    # --------------------------------------

    @staticmethod
    def get_database_info():

        """
        Return database configuration information.
        """

        return {

            "database_type": "SQLite",

            "database_path": str(
                Config.DATABASE_PATH
            ),

            "database_url": DATABASE_URL,

            "connected": DatabaseManager.check_connection()

        }

    # --------------------------------------
    # SESSION CLOSURE
    # --------------------------------------

    @staticmethod
    def close_session(session):

        """
        Safely close a database session.
        """

        if session is not None:

            try:

                session.close()

                logger.debug(
                    "Database session closed."
                )

                return True

            except Exception as error:

                handle_error(
                    module_name="Database",
                    error=error
                )

                return False

        return True

    # --------------------------------------
    # ENGINE DISPOSAL
    # --------------------------------------

    @staticmethod
    def shutdown():

        """
        Dispose of database engine resources.
        """

        try:

            engine.dispose()

            logger.info(
                "Database engine disposed."
            )

            report_health(
                module_name="Database",
                status="HEALTHY",
                message="Database resources released."
            )

            return True

        except Exception as error:

            handle_error(
                module_name="Database",
                error=error
            )

            return False


# ==========================================
# DATABASE INITIALIZATION FUNCTION
# ==========================================

def initialize_database():

    """
    Convenience function for database initialization.
    """

    return DatabaseManager.initialize()
