
"""
MistyCare - Application System Status Test

Tests application initialization and centralized
system health status retrieval.
"""

from main import MistyCareApplication
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.StatusTest")


# ==========================================
# TEST 1 - APPLICATION INITIALIZATION
# ==========================================

print("\n========== APPLICATION INITIALIZATION ==========")

application = MistyCareApplication()

startup_result = application.initialize()

assert startup_result is True
assert application.running is True
assert application.robot is not None

print("Application initialized successfully.")


# ==========================================
# TEST 2 - SYSTEM STATUS RETRIEVAL
# ==========================================

print("\n========== SYSTEM STATUS ==========")

system_status = application.get_system_status()

print("System status:", system_status)

assert system_status is not None

print("System status retrieval successful.")


# ==========================================
# TEST 3 - ROBOT STATUS
# ==========================================

print("\n========== ROBOT STATUS ==========")

robot_status = application.robot.get_status()

print("Robot status:", robot_status)

assert isinstance(robot_status, dict)

print("Robot status retrieval successful.")


# ==========================================
# TEST 4 - SHUTDOWN
# ==========================================

print("\n========== APPLICATION SHUTDOWN ==========")

shutdown_result = application.shutdown()

assert shutdown_result is True
assert application.running is False
assert application.robot is None

print("Application shutdown successful.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Application status test completed successfully."
)

print("\nALL APPLICATION STATUS TESTS PASSED.")
