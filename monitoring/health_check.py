
"""
AIstyCARE - System Health Monitoring

Provides a simple mechanism to report the
operational status of system components.
"""

from datetime import datetime

from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.Health")


# ==========================================
# HEALTH STATUS
# ==========================================

def report_health(
    module_name: str,
    status: str,
    message: str = ""
) -> dict:

    """
    Reports the health status of a system module.

    Args:
        module_name: Name of the monitored module.
        status: Current operational status.
        message: Additional status information.

    Returns:
        Dictionary containing health information.
    """

    health_report = {
        "module": module_name,
        "status": status.upper(),
        "message": message,
        "timestamp": datetime.now().isoformat()
    }

    # Keep arbitrary caller-provided detail out of logs.
    safe_module = str(module_name)[:80]
    log_message = f"Health Status | Module: {safe_module} | Status: {status.upper()}"

    if status.upper() == "HEALTHY":
        logger.info(log_message)

    elif status.upper() == "WARNING":
        logger.warning(log_message)

    elif status.upper() == "ERROR":
        logger.error(log_message)

    else:
        logger.warning(
            f"Unknown health status: {log_message}"
        )

    return health_report
