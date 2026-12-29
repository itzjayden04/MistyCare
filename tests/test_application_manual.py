"""
AIstyCARE - Application Controller Test
"""

from main import MistyCareApplication
from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.ApplicationTest")


# ==========================================
# TEST 1 - INITIALIZE APPLICATION
# ==========================================

print("\n========== INITIALIZATION TEST ==========")

application = MistyCareApplication()

print("Initial running state:", application.running)

assert application.running is False


# ==========================================
# TEST 2 - INITIALIZE
# ==========================================

print("\n========== STARTUP TEST ==========")

result = application.initialize()

print("Initialization result:", result)
print("Running state:", application.running)

assert result is True
assert application.running is True


# ==========================================
# TEST 3 - SHUTDOWN
# ==========================================

print("\n========== SHUTDOWN TEST ==========")

result = application.shutdown()

print("Shutdown result:", result)
print("Running state:", application.running)

assert result is True
assert application.running is False


# ==========================================
# COMPLETION
# ==========================================

logger.info("Application controller test completed.")

print("\nApplication controller test completed successfully.")