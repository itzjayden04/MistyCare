
"""
MistyCare - Manual Error Handler Test
"""

from monitoring.error_handler import handle_error, MistyCareError
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.Test")


# ==========================================
# TEST 1 - STANDARD ERROR HANDLING
# ==========================================

try:
    result = 10 / 0

except Exception as error:
    handle_error("TestModule", error)


# ==========================================
# TEST 2 - CUSTOM EXCEPTION
# ==========================================

try:
    raise MistyCareError("This is a test MistyCare exception.")

except MistyCareError as error:
    handle_error("TestModule", error)


# ==========================================
# TEST COMPLETION
# ==========================================

logger.info("Error handler test completed.")

print("\nError handler test completed.")
