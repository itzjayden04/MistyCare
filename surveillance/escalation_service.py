"""Human-gated, simulation-only escalation workflow for reviewed safety events."""

from datetime import datetime, timezone

from database.safety_escalation_repository import SafetyEscalationRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class SafetyEscalationService:
    """Track simulated queue attempts; never contact a person or external service."""

    PRIORITIES = {1, 2, 3, 4, 5}
    ATTEMPT_RESULTS = {"SIMULATED_DELIVERED", "SIMULATED_FAILED", "SIMULATED_NO_RESPONSE"}
    CONTACT_SLOTS = {"PRIMARY_CONTACT", "SECONDARY_CONTACT", "CARE_TEAM"}
    CONTACT_CHANNELS = {"CALL", "TEXT"}
    CONTACT_RESULTS = {"CONNECTED", "NO_ANSWER", "FAILED"}
    MAX_BATCH_SIZE = 200

    def __init__(self, repository=None, mode="SIMULATION"):
        self.logger = setup_logger("AIstyCARE.SafetyEscalation")
        self.repository = repository or SafetyEscalationRepository()
        self.mode = str(mode).strip().upper()

    def request_escalation(self, event_id, priority, requested_by):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Escalation workflow is restricted to simulation mode."}
        if not self._valid_id(event_id):
            return {"success": False, "error": "Safety event ID must be a positive integer."}
        if not isinstance(priority, int) or isinstance(priority, bool) or priority not in self.PRIORITIES:
            return {"success": False, "error": "Priority must be an integer from 1 to 5."}
        requested_by = self._text(requested_by, "requested_by", 100)
        if requested_by is None:
            return {"success": False, "error": "requested_by must contain 1–100 characters."}
        try:
            record, error = self.repository.create(event_id, priority, requested_by)
            if error == "NOT_FOUND":
                return {"success": False, "error": "Safety event was not found."}
            if error == "REVIEW_REQUIRED":
                return {"success": False, "error": "A human CONFIRMED review is required before escalation."}
            if error == "EXISTS":
                return {"success": False, "error": "An escalation already exists for this event."}
            return {"success": True, "escalation": record, "external_contact_attempted": False}
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Escalation could not be queued."))
            return {"success": False, "error": "Escalation could not be queued."}

    def get_escalation(self, escalation_id):
        if not self._valid_id(escalation_id):
            return {"success": False, "error": "Escalation ID must be a positive integer."}
        try:
            record = self.repository.get(escalation_id)
            if record is None:
                return {"success": False, "error": "Escalation was not found."}
            return {"success": True, "escalation": record, "external_contact_attempted": False}
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Escalation could not be loaded."))
            return {"success": False, "error": "Escalation could not be loaded."}

    def list_escalations(self, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_BATCH_SIZE:
            return {"success": False, "error": "limit must be an integer from 1 to 200."}
        try:
            return {
                "success": True,
                "escalations": self.repository.list(limit),
                "external_contact_attempted": False,
            }
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Escalation list could not be loaded."))
            return {"success": False, "escalations": [], "error": "Escalation list is unavailable."}

    def record_simulated_attempt(self, escalation_id, result, actor, note=None):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Simulated attempts are restricted to simulation mode."}
        if not self._valid_id(escalation_id):
            return {"success": False, "error": "Escalation ID must be a positive integer."}
        if not isinstance(result, str) or result.strip().upper() not in self.ATTEMPT_RESULTS:
            return {"success": False, "error": "Unsupported simulated attempt result."}
        actor = self._text(actor, "actor", 100)
        if actor is None:
            return {"success": False, "error": "actor must contain 1–100 characters."}
        if note is not None:
            note = self._text(note, "note", 500)
            if note is None:
                return {"success": False, "error": "note must contain at most 500 non-whitespace characters."}
        try:
            record, error = self.repository.record_attempt(
                escalation_id,
                result.strip().upper(),
                actor,
                note,
                datetime.now(timezone.utc),
            )
            if error == "NOT_FOUND":
                return {"success": False, "error": "Escalation was not found."}
            if error == "INVALID_STATE":
                return {"success": False, "error": "Escalation is not awaiting a simulated attempt."}
            if error == "MAX_ATTEMPTS":
                return {"success": False, "error": "Maximum simulated attempts have been reached."}
            return {
                "success": True,
                "escalation": record,
                "external_contact_attempted": False,
                "simulated_result": result.strip().upper(),
            }
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Simulated attempt could not be recorded."))
            return {"success": False, "error": "Simulated attempt could not be recorded."}

    def acknowledge(self, escalation_id, actor, note=None):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Simulated acknowledgement is restricted to simulation mode."}
        if not self._valid_id(escalation_id):
            return {"success": False, "error": "Escalation ID must be a positive integer."}
        actor = self._text(actor, "actor", 100)
        if actor is None:
            return {"success": False, "error": "actor must contain 1–100 characters."}
        if note is not None:
            note = self._text(note, "note", 500)
            if note is None:
                return {"success": False, "error": "note must contain at most 500 non-whitespace characters."}
        try:
            record, error = self.repository.acknowledge(
                escalation_id, actor, note, datetime.now(timezone.utc)
            )
            if error == "NOT_FOUND":
                return {"success": False, "error": "Escalation was not found."}
            if error == "INVALID_STATE":
                return {"success": False, "error": "Only a simulated delivered escalation can be acknowledged."}
            return {"success": True, "escalation": record, "external_contact_attempted": False}
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Escalation acknowledgement could not be recorded."))
            return {"success": False, "error": "Escalation acknowledgement could not be recorded."}

    def record_simulated_contact_attempt(
        self, escalation_id, contact_slot, channel, result, actor
    ):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Contact attempts are restricted to simulation mode."}
        if not self._valid_id(escalation_id):
            return {"success": False, "error": "Escalation ID must be a positive integer."}
        contact_slot = self._choice(contact_slot, self.CONTACT_SLOTS)
        channel = self._choice(channel, self.CONTACT_CHANNELS)
        result = self._choice(result, self.CONTACT_RESULTS)
        if contact_slot is None:
            return {"success": False, "error": "Unsupported simulated contact slot."}
        if channel is None:
            return {"success": False, "error": "Unsupported simulated contact channel."}
        if result is None:
            return {"success": False, "error": "Unsupported simulated contact outcome."}
        actor = self._text(actor, "actor", 100)
        if actor is None:
            return {"success": False, "error": "actor must contain 1–100 characters."}
        try:
            attempt, error = self.repository.record_contact_attempt(
                escalation_id,
                contact_slot,
                channel,
                "SIMULATED_" + result,
                actor,
                datetime.now(timezone.utc),
            )
            if error == "NOT_FOUND":
                return {"success": False, "error": "Escalation was not found."}
            if error == "INVALID_STATE":
                return {"success": False, "error": "Escalation is not awaiting a simulated contact attempt."}
            if error == "MAX_ATTEMPTS":
                return {"success": False, "error": "Maximum simulated attempts have been reached."}
            return {
                "success": True,
                "contact_attempt": attempt,
                "external_contact_attempted": False,
            }
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Simulated contact attempt could not be recorded."))
            return {"success": False, "error": "Simulated contact attempt could not be recorded."}

    def list_contact_attempts(self, escalation_id):
        if not self._valid_id(escalation_id):
            return {"success": False, "error": "Escalation ID must be a positive integer."}
        try:
            attempts = self.repository.contact_attempts(escalation_id)
            if attempts is None:
                return {"success": False, "error": "Escalation was not found."}
            return {
                "success": True,
                "attempts": attempts,
                "external_contact_attempted": False,
            }
        except Exception:
            handle_error("SafetyEscalation", RuntimeError("Simulated contact attempts could not be loaded."))
            return {"success": False, "attempts": [], "error": "Simulated contact attempts are unavailable."}

    @staticmethod
    def _valid_id(value):
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    @staticmethod
    def _text(value, name, maximum):
        if not isinstance(value, str):
            return None
        value = value.strip()
        if not value or len(value) > maximum:
            return None
        return value

    @staticmethod
    def _choice(value, options):
        if not isinstance(value, str) or value.strip().upper() not in options:
            return None
        return value.strip().upper()

    def get_status(self):
        return {
            "module": "SafetyEscalationService",
            "mode": self.mode,
            "repository_available": self.repository is not None,
            "external_delivery_available": False,
            "human_confirmation_required": True,
            "max_simulated_attempts": SafetyEscalationRepository.MAX_ATTEMPTS,
        }
