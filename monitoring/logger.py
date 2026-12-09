
"""
MistyCare - Central Logging System

Provides centralized logging for all MistyCare modules.
Logs are displayed in the terminal and saved to a log file.
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import Config


# ==========================================
# LOG DIRECTORY
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = BASE_DIR / "logs"

LOG_DIR.mkdir(parents=True, exist_ok=True)

# Tests set MISTYCARE_LOG_FILE so they never fill (and rotate away) the real server log.
LOG_FILE = Path(os.environ["MISTYCARE_LOG_FILE"]) if os.environ.get("MISTYCARE_LOG_FILE") else LOG_DIR / "mistycare.log"


# ==========================================
# LOG FORMAT
# ==========================================

LOG_FORMAT = (
    "%(asctime)s | %(levelname)-8s | "
    "%(name)s | %(message)s"
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


# ==========================================
# LOGGER INITIALIZATION
# ==========================================

def setup_logger(name: str = "MistyCare") -> logging.Logger:

    logger = logging.getLogger(name)

    # Prevent duplicate handlers
    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, Config.LOG_LEVEL.upper(), logging.INFO))

    formatter = logging.Formatter(
        LOG_FORMAT,
        datefmt=DATE_FORMAT
    )

    # --------------------------------------
    # Console Handler
    # --------------------------------------

    console_handler = logging.StreamHandler()

    console_handler.setFormatter(formatter)

    # --------------------------------------
    # File Handler
    # --------------------------------------

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8"
    )

    file_handler.setFormatter(formatter)

    # --------------------------------------
    # Attach Handlers
    # --------------------------------------

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    logger.propagate = False

    return logger


# ==========================================
# DEFAULT LOGGER
# ==========================================

logger = setup_logger()
