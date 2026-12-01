"""
MistyCare - Robot Movement Safety Test
"""

from robot.simulation import MistySimulation
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.MovementSafetyTest")


# ==========================================
# INITIALIZE
# ==========================================

robot = MistySimulation()

robot.connect()


# ==========================================
# TEST 1 - VALID LINEAR MOVEMENT
# ==========================================

print("\n========== VALID LINEAR MOVEMENT ==========")

result = robot.move(0.5, 0.0)

print("Result:", result)
print("Status:", robot.get_status())


# ==========================================
# TEST 2 - VALID ROTATIONAL MOVEMENT
# ==========================================

print("\n========== VALID ROTATIONAL MOVEMENT ==========")

result = robot.move(0.0, 1.0)

print("Result:", result)
print("Status:", robot.get_status())


# ==========================================
# TEST 3 - MAXIMUM BOUNDARY VALUES
# ==========================================

print("\n========== MAXIMUM BOUNDARY VALUES ==========")

result = robot.move(1.0, 1.0)

print("Result:", result)


# ==========================================
# TEST 4 - INVALID LINEAR VELOCITY
# ==========================================

print("\n========== INVALID LINEAR VELOCITY ==========")

result = robot.move(1.5, 0.0)

print("Result:", result)


# ==========================================
# TEST 5 - INVALID ANGULAR VELOCITY
# ==========================================

print("\n========== INVALID ANGULAR VELOCITY ==========")

result = robot.move(0.0, -2.0)

print("Result:", result)


# ==========================================
# TEST 6 - STOP
# ==========================================

print("\n========== STOP ==========")

robot.stop()

print("Status:", robot.get_status())


# ==========================================
# DISCONNECT
# ==========================================

robot.disconnect()


# ==========================================
# COMPLETION
# ==========================================

logger.info("Movement safety test completed.")

print("\nMovement safety test completed successfully.")