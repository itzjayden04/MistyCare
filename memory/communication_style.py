"""Validated user-selected communication adaptation settings."""

from database.communication_style_repository import CommunicationStyleRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class CommunicationStyleService:
    TONES = {"WARM", "CALM", "DIRECT"}
    VERBOSITIES = {"BRIEF", "STANDARD", "DETAILED"}

    def __init__(self, repository=None):
        self.logger = setup_logger("MistyCare.CommunicationStyle")
        self.repository = repository or CommunicationStyleRepository()

    def get_settings(self):
        try:
            return {"success": True, "settings": self.repository.get()}
        except Exception:
            handle_error("CommunicationStyle", RuntimeError("Communication style settings could not be loaded."))
            return {"success": False, "error": "Communication style settings are unavailable."}

    def update_settings(self, enabled, tone, verbosity):
        if not isinstance(enabled, bool):
            return {"success": False, "error": "enabled must be a boolean."}
        tone = self._choice(tone, self.TONES, "tone")
        if tone is None:
            return {"success": False, "error": "Unsupported communication tone."}
        verbosity = self._choice(verbosity, self.VERBOSITIES, "verbosity")
        if verbosity is None:
            return {"success": False, "error": "Unsupported response length."}
        try:
            settings = self.repository.save(enabled, tone, verbosity)
            return {"success": True, "settings": settings}
        except Exception:
            handle_error("CommunicationStyle", RuntimeError("Communication style settings could not be saved."))
            return {"success": False, "error": "Communication style settings could not be saved."}

    def get_prompt_profile(self):
        """Return only the allowlisted settings that the user opted to apply."""
        try:
            settings = self.repository.get(audit_action="COMMUNICATION_STYLE_APPLIED")
            if not settings["enabled"]:
                return None
            if (not isinstance(settings.get("tone"), str)
                    or settings["tone"].upper() not in self.TONES
                    or not isinstance(settings.get("verbosity"), str)
                    or settings["verbosity"].upper() not in self.VERBOSITIES):
                handle_error("CommunicationStyle", RuntimeError("Stored communication style is invalid."))
                return None
            return {"enabled": True, "tone": settings["tone"], "verbosity": settings["verbosity"]}
        except Exception:
            handle_error("CommunicationStyle", RuntimeError("Communication style could not be applied."))
            return None

    @staticmethod
    def _choice(value, choices, field):
        if not isinstance(value, str):
            return None
        normalized = value.strip().upper()
        return normalized if normalized in choices else None

    def get_status(self):
        return {
            "module": "CommunicationStyleService",
            "available": self.repository is not None,
            "supported_tones": sorted(self.TONES),
            "supported_verbosity": sorted(self.VERBOSITIES),
        }
