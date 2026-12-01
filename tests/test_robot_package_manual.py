"""
MistyCare - Robot Package Verification
"""

from robot import RobotInterface, MistySimulation
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.RobotPackageTest")


# ==========================================
# TEST 1 - PACKAGE IMPORTS
# ==========================================

print("\n========== PACKAGE IMPORT TEST ==========")

print("RobotInterface:", RobotInterface)
print("MistySimulation:", MistySimulation)


# ==========================================
# TEST 2 - SIMULATION INITIALIZATION
# ==========================================

print("\n========== INITIALIZATION TEST ==========")

robot = MistySimulation()

print(robot.get_status())


# ==========================================
# TEST 3 - CONNECT
# ==========================================

print("\n========== CONNECTION TEST ==========")

assert robot.connect() is True


# ==========================================
# TEST 4 - MOVEMENT
# ==========================================

print("\n========== MOVEMENT TEST ==========")

assert robot.move(0.5, 0.0) is True

print(robot.get_status())


# ==========================================
# TEST 5 - SPEECH
# ==========================================

print("\n========== SPEECH TEST ==========")

assert robot.speak(
    "MistyCare robot package verification."
) is True


# ==========================================
# TEST 6 - STOP
# ==========================================

print("\n========== STOP TEST ==========")

assert robot.stop() is True

print(robot.get_status())


# ==========================================
# TEST 7 - DISCONNECT
# ==========================================

print("\n========== DISCONNECTION TEST ==========")

assert robot.disconnect() is True

print(robot.get_status())


# ==========================================
# COMPLETION
# ==========================================

logger.info("Robot package verification completed.")

print("\nRobot package verification completed successfully.")