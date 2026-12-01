
"""
MistyCare - Application Lifecycle Test

Tests the complete application lifecycle,
including robot initialization, simulation
operations and shutdown.
"""

from main import MistyCareApplication
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.LifecycleTest")


# ==========================================
# TEST 1 - CREATE APPLICATION
# ==========================================

print("\n========== APPLICATION CREATION ==========")

application = MistyCareApplication()

assert application.running is False
assert application.robot is None

print("Application created successfully.")


# ==========================================
# TEST 2 - INITIALIZE APPLICATION
# ==========================================

print("\n========== APPLICATION INITIALIZATION ==========")

startup_result = application.initialize()

assert startup_result is True
assert application.running is True
assert application.robot is not None

print("Application initialization successful.")


# ==========================================
# TEST 3 - ROBOT STATUS
# ==========================================

print("\n========== ROBOT STATUS ==========")

robot_status = application.robot.get_status()

print("Robot status:", robot_status)

assert isinstance(robot_status, dict)

print("Robot status test passed.")


# ==========================================
# TEST 4 - ROBOT SPEECH
# ==========================================

print("\n========== ROBOT SPEECH ==========")

speech_result = application.robot.speak(
    "MistyCare simulation is operational."
)

assert speech_result is True

print("Robot speech simulation successful.")


# ==========================================
# TEST 5 - ROBOT LED
# ==========================================

print("\n========== ROBOT LED ==========")

led_result = application.robot.set_led(
    0,
    255,
    0
)

assert led_result is True

print("Robot LED simulation successful.")


# ==========================================
# TEST 6 - ROBOT MOVEMENT
# ==========================================

print("\n========== ROBOT MOVEMENT ==========")

movement_result = application.robot.move(
    0.2,
    0.0
)

assert movement_result is True

print("Robot movement simulation successful.")


# ==========================================
# TEST 7 - ROBOT STOP
# ==========================================

print("\n========== ROBOT STOP ==========")

stop_result = application.robot.stop()

assert stop_result is True

print("Robot stop simulation successful.")


# ==========================================
# TEST 8 - SHUTDOWN APPLICATION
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
    "Application lifecycle test completed successfully."
)

print("\nALL APPLICATION LIFECYCLE TESTS PASSED.")
