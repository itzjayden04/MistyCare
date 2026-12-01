"""
MistyCare - Monitoring Package Verification
"""

from monitoring import (
    setup_logger,
    handle_error,
    MistyCareError,
    report_health,
    SystemMonitor
)


# ==========================================
# TEST 1 - PACKAGE IMPORTS
# ==========================================

logger = setup_logger("MistyCare.PackageTest")

logger.info("Monitoring package imports successful.")


# ==========================================
# TEST 2 - HEALTH REPORT
# ==========================================

health = report_health(
    module_name="PackageTest",
    status="HEALTHY",
    message="Monitoring package is functioning."
)

print("\nHealth Report:")
print(health)


# ==========================================
# TEST 3 - SYSTEM MONITOR
# ==========================================

monitor = SystemMonitor()

monitor.register_module(
    "AI",
    "HEALTHY",
    "AI module is ready."
)

monitor.register_module(
    "Robot",
    "WARNING",
    "Robot is operating in simulation mode."
)

system_status = monitor.get_system_status()

print("\nSystem Status:")
print(system_status)


# ==========================================
# TEST 4 - ERROR HANDLER IMPORT
# ==========================================

try:
    raise MistyCareError(
        "Testing package-level error handling."
    )

except MistyCareError as error:
    handle_error(
        "PackageTest",
        error
    )


# ==========================================
# TEST COMPLETION
# ==========================================

logger.info("Monitoring package verification completed.")

print("\nMonitoring package verification completed successfully.")