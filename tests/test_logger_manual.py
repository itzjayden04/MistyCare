
"""
AIstyCARE - Manual Logger Test
"""

from monitoring.logger import setup_logger


# Create a test logger
test_logger = setup_logger("AIstyCARE.Test")


# Test different logging levels
test_logger.debug("This is a DEBUG message.")
test_logger.info("Logger system initialized successfully.")
test_logger.warning("This is a WARNING message.")
test_logger.error("This is an ERROR message.")
test_logger.critical("This is a CRITICAL message.")

print("\nLogger test completed.")
