
"""
AIstyCARE - Startup Failure Handling Test

Tests how the application handles:
1. Robot simulation connection failure
2. Invalid robot mode configuration
3. Application state after startup failure
"""

from unittest.mock import patch

from config import Config
from main import MistyCareApplication
from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.FailureTest")


# ==========================================
# TEST 1 - ROBOT CONNECTION FAILURE
# ==========================================

print("\n========== ROBOT CONNECTION FAILURE TEST ==========")


class FailedRobotSimulation:

    """
    Simulates a robot connection failure.
    """

    def connect(self):

        print("Simulated robot connection failure.")

        return False

    def disconnect(self):

        return True


with patch(
    "main.MistySimulation",
    FailedRobotSimulation
):

    application = MistyCareApplication()

    startup_result = application.initialize()

    print("Startup result:", startup_result)
    print("Running state:", application.running)
    print("Robot instance:", application.robot)

    assert startup_result is False
    assert application.running is False
    assert application.robot is None

print("Robot connection failure handled successfully.")


# ==========================================
# TEST 2 - INVALID ROBOT MODE
# ==========================================

print("\n========== INVALID ROBOT MODE TEST ==========")

original_robot_mode = Config.ROBOT_MODE

try:

    Config.ROBOT_MODE = "INVALID_MODE"

    application = MistyCareApplication()

    startup_result = application.initialize()

    print("Startup result:", startup_result)
    print("Running state:", application.running)

    assert startup_result is False
    assert application.running is False
    assert application.robot is None

    print("Invalid robot mode handled successfully.")

finally:

    Config.ROBOT_MODE = original_robot_mode


# ==========================================
# TEST 3 - APPLICATION STATE VERIFICATION
# ==========================================

print("\n========== APPLICATION STATE VERIFICATION ==========")

assert application.running is False

print("Application correctly remains stopped after failure.")


# ==========================================
# COMPLETION
# ==========================================

logger.info(
    "Application failure handling test completed successfully."
)

print("\nALL APPLICATION FAILURE TESTS PASSED.")
