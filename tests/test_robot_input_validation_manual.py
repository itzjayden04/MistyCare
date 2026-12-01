"""
MistyCare - Robot Input Validation Test
"""

import math

from robot.simulation import MistySimulation
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.InputValidationTest")


# ==========================================
# INITIALIZE SIMULATION
# ==========================================

robot = MistySimulation()

robot.connect()


# ==========================================
# TEST 1 - VALID INPUTS
# ==========================================

print("\n========== VALID INPUTS ==========")

assert robot.move(0.5, 0.0) is True
assert robot.move(-1.0, 1.0) is True

print("Valid movement inputs accepted.")


# ==========================================
# TEST 2 - STRING INPUTS
# ==========================================

print("\n========== STRING INPUTS ==========")

assert robot.move("0.5", 0.0) is False
assert robot.move(0.0, "1.0") is False

print("String inputs rejected.")


# ==========================================
# TEST 3 - BOOLEAN INPUTS
# ==========================================

print("\n========== BOOLEAN INPUTS ==========")

assert robot.move(True, 0.0) is False
assert robot.move(0.0, False) is False

print("Boolean inputs rejected.")


# ==========================================
# TEST 4 - NAN INPUTS
# ==========================================

print("\n========== NAN INPUTS ==========")

assert robot.move(math.nan, 0.0) is False
assert robot.move(0.0, math.nan) is False

print("NaN inputs rejected.")


# ==========================================
# TEST 5 - INFINITY INPUTS
# ==========================================

print("\n========== INFINITY INPUTS ==========")

assert robot.move(math.inf, 0.0) is False
assert robot.move(0.0, -math.inf) is False

print("Infinity inputs rejected.")


# ==========================================
# TEST 6 - OUT-OF-RANGE INPUTS
# ==========================================

print("\n========== OUT-OF-RANGE INPUTS ==========")

assert robot.move(1.5, 0.0) is False
assert robot.move(0.0, -1.5) is False

print("Out-of-range inputs rejected.")


# ==========================================
# TEST 7 - STOP
# ==========================================

print("\n========== STOP ==========")

robot.stop()

print(robot.get_status())


# ==========================================
# DISCONNECT
# ==========================================

robot.disconnect()


# ==========================================
# COMPLETION
# ==========================================

logger.info("Input validation test completed.")

print("\nAll input validation tests passed.")