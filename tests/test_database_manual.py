
"""
AIstyCARE - Database Infrastructure Test

Tests:
1. Database initialization
2. Connection verification
3. Database information
4. Session creation
5. Session closure
6. Database shutdown
"""

from database import DatabaseManager
from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.DatabaseTest")


# ==========================================
# TEST 1 - DATABASE INITIALIZATION
# ==========================================

print("\n========== DATABASE INITIALIZATION ==========")

initialization_result = DatabaseManager.initialize()

print("Initialization result:", initialization_result)

assert initialization_result is True

print("Database initialization successful.")


# ==========================================
# TEST 2 - CONNECTION VERIFICATION
# ==========================================

print("\n========== DATABASE CONNECTION ==========")

connection_result = DatabaseManager.check_connection()

print("Connection result:", connection_result)

assert connection_result is True

print("Database connection successful.")


# ==========================================
# TEST 3 - DATABASE INFORMATION
# ==========================================

print("\n========== DATABASE INFORMATION ==========")

database_info = DatabaseManager.get_database_info()

print("Database information:", database_info)

assert database_info["database_type"] == "SQLite"
assert database_info["connected"] is True

print("Database information retrieval successful.")


# ==========================================
# TEST 4 - SESSION CREATION
# ==========================================

print("\n========== SESSION CREATION ==========")

session = DatabaseManager.get_session()

assert session is not None

print("Database session created successfully.")


# ==========================================
# TEST 5 - SESSION CLOSURE
# ==========================================

print("\n========== SESSION CLOSURE ==========")

session_result = DatabaseManager.close_session(
    session
)

assert session_result is True

print("Database session closed successfully.")


# ==========================================
# TEST 6 - DATABASE SHUTDOWN
# ==========================================

print("\n========== DATABASE SHUTDOWN ==========")

shutdown_result = DatabaseManager.shutdown()

assert shutdown_result is True

print("Database shutdown successful.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Database infrastructure test completed successfully."
)

print("\nALL DATABASE INFRASTRUCTURE TESTS PASSED.")
