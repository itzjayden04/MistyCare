
"""
AIstyCARE - Centralized Error Handling

Provides standardized error reporting across AIstyCARE modules.
"""

from monitoring.logger import setup_logger
from monitoring.diagnostics import diagnostic_events


# ==========================================
# CENTRAL ERROR HANDLER
# ==========================================

def handle_error(
    module_name: str,
    error: Exception,
    raise_error: bool = False
) -> None:

    """
    Handles errors consistently across AIstyCARE.

    Args:
        module_name: Name of the module reporting the error.
        error: The exception that occurred.
        raise_error: Whether to re-raise the original exception.
    """

    event = diagnostic_events.record_error(module_name, error)
    logger = setup_logger(f"AIstyCARE.{event['module']}")
    # Exception text/tracebacks can contain user content, local paths or secrets.
    logger.error(
        "Module failure. Module: %s | Error type: %s",
        event["module"],
        event["error_type"],
    )

    if raise_error:
        raise error


# ==========================================
# CUSTOM APPLICATION EXCEPTION
# ==========================================

class MistyCareError(Exception):

    """
    Base exception for AIstyCARE application errors.
    """

    pass
