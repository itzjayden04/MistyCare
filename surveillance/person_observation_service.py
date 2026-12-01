"""Consent-aware familiarity aliases and explicitly simulated person events."""

import math
import re

from database.familiar_person_repository import FamiliarPersonRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class PersonObservationService:
    """Record user-entered observations without implying automatic detection."""

    _ALIAS = re.compile(r"^[^\x00-\x1f\x7f]{1,80}$")

    def __init__(self, event_service, repository=None, mode="SIMULATION"):
        self.logger = setup_logger("MistyCare.PersonObservation")
        self.event_service = event_service
        self.repository = repository or FamiliarPersonRepository()
        self.mode = str(mode).strip().upper()

    def list_familiar_people(self):
        try:
            return {"success": True, "people": self.repository.list(), "biometric_data_stored": False}
        except Exception:
            handle_error("PersonObservation", RuntimeError("Familiarity settings could not be loaded."))
            return {"success": False, "error": "Familiarity settings are unavailable."}

    def add_familiar_person(self, alias, consent_confirmed):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Manual familiarity configuration is restricted to simulation mode."}
        try:
            normalized = self._validate_alias(alias)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        if consent_confirmed is not True:
            return {"success": False, "error": "Explicit consent confirmation is required."}
        try:
            person = self.repository.save(normalized)
            return {"success": True, "person": person, "biometric_data_stored": False}
        except Exception:
            handle_error("PersonObservation", RuntimeError("Familiarity alias could not be saved."))
            return {"success": False, "error": "Familiarity alias could not be saved."}

    def remove_familiar_person(self, person_id):
        if not isinstance(person_id, int) or isinstance(person_id, bool) or person_id < 1:
            return {"success": False, "error": "Person ID must be a positive integer."}
        try:
            if not self.repository.delete(person_id):
                return {"success": False, "error": "Familiarity entry was not found."}
            return {"success": True, "person_id": person_id, "deleted": True}
        except Exception:
            handle_error("PersonObservation", RuntimeError("Familiarity alias could not be removed."))
            return {"success": False, "error": "Familiarity alias could not be removed."}

    def record_simulated_observation(self, alias, confidence, severity="LOW"):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Simulated person observations are restricted to simulation mode."}
        if (not isinstance(confidence, (int, float)) or isinstance(confidence, bool)
                or not math.isfinite(confidence) or not 0 <= confidence <= 1):
            return {"success": False, "error": "confidence must be a finite number from 0 to 1."}
        if alias is None:
            event_type = "UNRECOGNIZED_PERSON"
            familiarity = "UNREGISTERED"
        else:
            try:
                normalized = self._validate_alias(alias)
            except ValueError as exc:
                return {"success": False, "error": str(exc)}
            try:
                people = self.repository.list()
            except Exception:
                handle_error("PersonObservation", RuntimeError("Familiarity settings could not be loaded."))
                return {"success": False, "error": "Familiarity settings are unavailable."}
            if not any(person["alias"].casefold() == normalized.casefold() and person["consent_confirmed"] for person in people):
                return {"success": False, "error": "Alias is not registered with confirmed consent."}
            event_type = "PERSON_PRESENCE"
            familiarity = "USER_DECLARED_FAMILIAR"

        result = self.event_service.record_observation(
            event_type=event_type,
            severity=severity,
            confidence=confidence,
            source="SIMULATED_USER_INPUT",
        )
        if not result.get("success"):
            return result
        return {
            "success": True,
            "event": result["event"],
            "familiarity": familiarity,
            "automatically_detected": False,
            "emergency_confirmed": False,
        }

    @classmethod
    def _validate_alias(cls, alias):
        if not isinstance(alias, str):
            raise ValueError("Alias must be text.")
        normalized = alias.strip()
        if not cls._ALIAS.fullmatch(normalized):
            raise ValueError("Alias must contain 1–80 printable characters.")
        return normalized

    def get_status(self):
        return {
            "module": "PersonObservationService",
            "mode": self.mode,
            "available": self.repository is not None and self.event_service is not None,
            "automated_detection_available": False,
            "tracking_available": False,
            "biometric_data_stored": False,
        }
