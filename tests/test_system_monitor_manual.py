
"""
AIstyCARE - System Monitor Integration Test
"""

from monitoring.system_monitor import SystemMonitor
from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.SystemMonitorTest")


# ==========================================
# INITIALIZE SYSTEM MONITOR
# ==========================================

monitor = SystemMonitor()


# ==========================================
# REGISTER SIMULATED MODULES
# ==========================================

monitor.register_module(
    "AI",
    "HEALTHY",
    "AI module is ready."
)

monitor.register_module(
    "Memory",
    "HEALTHY",
    "Memory module is ready."
)

monitor.register_module(
    "Robot",
    "WARNING",
    "Aisty is disconnected. Simulation mode is active."
)

monitor.register_module(
    "Speech",
    "HEALTHY",
    "Speech module is ready."
)

monitor.register_module(
    "Surveillance",
    "ERROR",
    "Surveillance module is not initialized."
)


# ==========================================
# GENERATE SYSTEM SUMMARY
# ==========================================

system_status = monitor.get_system_status()


# ==========================================
# DISPLAY SYSTEM SUMMARY
# ==========================================

print("\n========== AISTYCARE SYSTEM STATUS ==========")

print("Overall Status:", system_status["overall_status"])
print("Total Modules:", system_status["total_modules"])
print("Healthy Modules:", system_status["healthy_modules"])
print("Warning Modules:", system_status["warning_modules"])
print("Error Modules:", system_status["error_modules"])


# ==========================================
# DISPLAY INDIVIDUAL MODULE STATUS
# ==========================================

print("\n========== MODULE DETAILS ==========")

for module_name, details in system_status["modules"].items():

    print(
        f"{module_name}: {details['status']} "
        f"| {details['message']}"
    )


# ==========================================
# TEST COMPLETION
# ==========================================

logger.info("System monitor integration test completed.")

print("\nSystem monitor integration test completed.")
