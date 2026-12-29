
"""
AIstyCARE - Manual Health Check Test
"""

from monitoring.health_check import report_health
from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.HealthTest")


# ==========================================
# TEST 1 - HEALTHY MODULE
# ==========================================

ai_health = report_health(
    module_name="AI",
    status="HEALTHY",
    message="AI module is ready."
)

print("\nAI Health Report:")
print(ai_health)


# ==========================================
# TEST 2 - WARNING MODULE
# ==========================================

robot_health = report_health(
    module_name="Robot",
    status="WARNING",
    message="Robot is currently operating in simulation mode."
)

print("\nRobot Health Report:")
print(robot_health)


# ==========================================
# TEST 3 - ERROR MODULE
# ==========================================

surveillance_health = report_health(
    module_name="Surveillance",
    status="ERROR",
    message="Surveillance module is not initialized."
)

print("\nSurveillance Health Report:")
print(surveillance_health)


# ==========================================
# TEST COMPLETION
# ==========================================

logger.info("Health check test completed.")

print("\nHealth check test completed.")
