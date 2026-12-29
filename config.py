
"""
AIstyCARE - Central Configuration Management

Loads application settings from the .env file.
"""

import os

from pathlib import Path

from dotenv import load_dotenv


# ==========================================
# PROJECT ROOT
# ==========================================

BASE_DIR = Path(__file__).resolve().parent


# ==========================================
# LOAD ENVIRONMENT VARIABLES
# ==========================================

# .env is the source of truth. VS Code ("python.terminal.useEnvFile") copies
# .env into a terminal when it opens, so after editing .env an old terminal
# still carries stale values; override=True makes the current file win.
# Exception: DATABASE_PATH may be set by the caller (tests use a scratch DB).
_caller_database_path = os.environ.get("DATABASE_PATH")
load_dotenv(
    BASE_DIR / ".env",
    override=True
)
if _caller_database_path is not None:
    os.environ["DATABASE_PATH"] = _caller_database_path
# Automated tests must never drive the real robot, whatever .env says
# (set by tests/__init__.py).
if os.environ.get("MISTYCARE_FORCE_SIMULATION") == "1":
    os.environ["ROBOT_MODE"] = "SIMULATION"


# ==========================================
# CONFIGURATION CLASS
# ==========================================

class Config:

    # Project root, exposed for modules that resolve project-relative paths
    # (for example database/backup_service.py).
    BASE_DIR = BASE_DIR

    # ======================================
    # APPLICATION
    # ======================================

    APP_NAME = os.getenv(
        "APP_NAME",
        "AIstyCARE"
    )
    if APP_NAME.strip().lower() == "mistycare":  # .env files written before the 2026-12-30 rename
        APP_NAME = "AIstyCARE"

    APP_ENV = os.getenv(
        "APP_ENV",
        "development"
    )

    LOG_LEVEL = os.getenv(
        "LOG_LEVEL",
        "INFO"
    )


    # ======================================
    # ROBOT
    # ======================================

    ROBOT_MODE = os.getenv(
        "ROBOT_MODE",
        "SIMULATION"
    )

    MISTY_IP = os.getenv(
        "MISTY_IP",
        "127.0.0.1"
    )

    # Safety cap for real-robot driving, as a percent of Aisty's top speed.
    MISTY_MAX_SPEED_PERCENT = float(os.getenv("MISTY_MAX_SPEED_PERCENT", "20"))

    MISTY_PORT = int(
        os.getenv(
            "MISTY_PORT",
            "80"
        )
    )


    # ======================================
    # DEEPSEEK AI
    # ======================================

    DEEPSEEK_API_KEY = os.getenv(
        "DEEPSEEK_API_KEY",
        ""
    )

    DEEPSEEK_MODEL = os.getenv(
        "DEEPSEEK_MODEL",
        "deepseek-flash"
    )

    # Protects the local backend API. Keep this value secret and never log it.
    BACKEND_API_TOKEN = os.getenv(
        "BACKEND_API_TOKEN",
        ""
    )

    # Optional read-only token (GET only), e.g. for a family member's dashboard.
    BACKEND_VIEWER_TOKEN = os.getenv("BACKEND_VIEWER_TOKEN", "")

    # Data retention (owner policy 2026-12-01): important data 6 months,
    # everyday data 1 month. Set RETENTION_ENABLED=false to turn it off.
    RETENTION_ENABLED = os.getenv("RETENTION_ENABLED", "true").strip().lower() != "false"
    RETENTION_IMPORTANT_DAYS = int(os.getenv("RETENTION_IMPORTANT_DAYS", "180"))
    RETENTION_EVERYDAY_DAYS = int(os.getenv("RETENTION_EVERYDAY_DAYS", "30"))

    # DeepSeek may choose safe, pre-defined moves (wheels only after a clear distance reading).
    # Patrol mode (2026-12-08): the one switch for everything Aisty does with its wheels
    # by itself (roaming, DeepSeek-chosen moves, turning to a caller). Off at start-up so
    # Aisty never drives off a table; switch it on in the dashboard once it is on the floor.
    # (AUTONOMOUS_MOVEMENT is the older name and still works.)
    PATROL_MODE = os.getenv("PATROL_MODE", os.getenv("AUTONOMOUS_MOVEMENT", "false")).strip().lower() == "true"
    AUTONOMOUS_MOVEMENT = PATROL_MODE
    # Self-movement speed, 0.2 (turtle) .. 1.0 (rabbit), always within MISTY_MAX_SPEED_PERCENT.
    MOTION_SPEED = float(os.getenv("MOTION_SPEED", "0.6") or 0.6)

    # Pet-like behaviour (2026-12-08): turn to the voice, look at faces, come/follow/handshake.
    PET_BEHAVIOUR = os.getenv("PET_BEHAVIOUR", "true").strip().lower() != "false"
    # Owner request 2026-12-08: every Aisty sensor always on, including the camera
    # (face recognition starts with AIstyCARE; it can still be switched off in Faces).
    FACE_RECOGNITION_AT_START = os.getenv("FACE_RECOGNITION_AT_START", "true").strip().lower() != "false"
    # Aisty's on-board object detector (person, chair, cup, cat, ...), always on (2026-12-09).
    OBJECT_DETECTION = os.getenv("OBJECT_DETECTION", "true").strip().lower() != "false"
    # Camera safety and mood (falls, lying still, mood) - offline models in models/vision.
    VISION_ENABLED = os.getenv("VISION_ENABLED", "true").strip().lower() != "false"
    VISION_INTERVAL_S = float(os.getenv("VISION_INTERVAL_S", "2.5") or 2.5)
    VISION_MODEL_DIR = os.getenv("VISION_MODEL_DIR", "models/vision")
    # Which speech-direction reading means "straight ahead", and the turn direction.
    # Calibrate with: python -m tests.hardware_misty_manual doa
    DOA_FRONT_DEGREES = float(os.getenv("DOA_FRONT_DEGREES", "90") or 90)
    DOA_LEFT_IS_POSITIVE = os.getenv("DOA_LEFT_IS_POSITIVE", "true").strip().lower() != "false"
    FACE_LEFT_IS_POSITIVE = os.getenv("FACE_LEFT_IS_POSITIVE", "true").strip().lower() != "false"

    # Always-on "Hello Aisty" assistant (real robot only).
    ASSISTANT_ENABLED = os.getenv("ASSISTANT_ENABLED", "true").strip().lower() != "false"

    # Optional offline Vosk model directory; no cloud speech fallback is used.
    SPEECH_MODEL_PATH = os.getenv("SPEECH_MODEL_PATH", "")


    # ======================================
    # DATABASE
    # ======================================

    DATABASE_PATH = BASE_DIR / os.getenv(
        "DATABASE_PATH",
        "data/mistycare.db"
    )


# ==========================================
# DATABASE DIRECTORY
# ==========================================

Config.DATABASE_PATH.parent.mkdir(

    parents=True,

    exist_ok=True

)
