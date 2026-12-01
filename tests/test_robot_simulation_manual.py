"""
MistyCare - Robot Simulation Test
"""

from robot.simulation import MistySimulation
from monitoring.logger import setup_logger


logger = setup_logger("MistyCare.RobotSimulationTest")


# ==========================================
# TEST 1 - INITIALIZE SIMULATION
# ==========================================

robot = MistySimulation()

print("\n========== INITIAL STATUS ==========")
print(robot.get_status())


# ==========================================
# TEST 2 - DISCONNECTED STATE
# ==========================================

print("\n========== DISCONNECTED TEST ==========")

movement_result = robot.move(0.5, 0.0)
speech_result = robot.speak("Hello!")

print("Movement while disconnected:", movement_result)
print("Speech while disconnected:", speech_result)


# ==========================================
# TEST 3 - CONNECT
# ==========================================

print("\n========== CONNECTION TEST ==========")

connection_result = robot.connect()

print("Connection result:", connection_result)


# ==========================================
# TEST 4 - MOVEMENT
# ==========================================

print("\n========== MOVEMENT TEST ==========")

movement_result = robot.move(0.5, 0.0)

print("Movement result:", movement_result)
print("Movement status:", robot.get_status())


# ==========================================
# TEST 5 - STOP
# ==========================================

print("\n========== STOP TEST ==========")

stop_result = robot.stop()

print("Stop result:", stop_result)
print("Movement status:", robot.get_status())


# ==========================================
# TEST 6 - SPEECH
# ==========================================

print("\n========== SPEECH TEST ==========")

speech_result = robot.speak(
    "Hello! I am MistyCare running in simulation mode."
)

print("Speech result:", speech_result)


# ==========================================
# TEST 7 - LED
# ==========================================

print("\n========== LED TEST ==========")

led_result = robot.set_led(0, 255, 0)

print("LED result:", led_result)
print("LED status:", robot.get_status())


# ==========================================
# TEST 8 - INVALID LED VALUES
# ==========================================

print("\n========== INVALID LED TEST ==========")

invalid_led_result = robot.set_led(300, -10, 0)

print("Invalid LED result:", invalid_led_result)


# ==========================================
# TEST 9 - DISCONNECT
# ==========================================

print("\n========== DISCONNECT TEST ==========")

disconnect_result = robot.disconnect()

print("Disconnect result:", disconnect_result)
print("Final status:", robot.get_status())


# ==========================================
# TEST COMPLETION
# ==========================================

logger.info("Robot simulation test completed.")

print("\nRobot simulation test completed successfully.")