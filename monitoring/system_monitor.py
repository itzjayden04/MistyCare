
"""
MistyCare - System Monitor

Aggregates health reports from individual modules
into a centralized system status report.
"""

from monitoring.health_check import report_health
from monitoring.logger import setup_logger
from monitoring.diagnostics import diagnostic_events


logger = setup_logger("MistyCare.SystemMonitor")


# ==========================================
# SYSTEM MONITOR
# ==========================================

class SystemMonitor:

    def __init__(self):

        self.modules = {}

    # --------------------------------------
    # REGISTER MODULE STATUS
    # --------------------------------------

    def register_module(
        self,
        module_name: str,
        status: str,
        message: str = ""
    ) -> dict:

        health = report_health(
            module_name=module_name,
            status=status,
            message=message
        )

        self.modules[module_name] = health
        diagnostic_events.record_status(module_name, status)

        return health

    # --------------------------------------
    # GET ALL MODULE STATUS
    # --------------------------------------

    def get_system_status(self) -> dict:

        total_modules = len(self.modules)

        healthy = sum(
            1 for module in self.modules.values()
            if module["status"] == "HEALTHY"
        )

        warnings = sum(
            1 for module in self.modules.values()
            if module["status"] == "WARNING"
        )

        errors = sum(
            1 for module in self.modules.values()
            if module["status"] == "ERROR"
        )

        if errors > 0:
            overall_status = "ERROR"

        elif warnings > 0:
            overall_status = "WARNING"

        else:
            overall_status = "HEALTHY"

        summary = {
            "overall_status": overall_status,
            "total_modules": total_modules,
            "healthy_modules": healthy,
            "warning_modules": warnings,
            "error_modules": errors,
            "modules": self.modules
        }

        logger.info(
            "System Summary | Status: %s | Modules: %d | "
            "Healthy: %d | Warnings: %d | Errors: %d",
            overall_status,
            total_modules,
            healthy,
            warnings,
            errors
        )

        return summary
