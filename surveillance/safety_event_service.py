"""Safety observation lifecycle with explicit uncertainty and human review."""

import math
from datetime import datetime, timezone

from database.safety_event_repository import SafetyEventRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class SafetyEventService:
    """Record sensor observations; never convert confidence into emergency truth."""

    EVENT_TYPES = {
        "PERSON_PRESENCE",
        "UNRECOGNIZED_PERSON",
        "SUSPICIOUS_ACTIVITY",
        "VISUAL_SMOKE",
        "VISUAL_FLAME",
        "SMOKE_ALARM",
        "SCREAM",
        "CRASH",
        "GLASS_BREAK",
        "FALL_SUSPECTED",
        "DANGEROUS_ACTION",
        "NIGHT_MOVEMENT",
        "OTHER",
    }
    SEVERITIES = {"INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
    REVIEW_OUTCOMES = {"CONFIRMED", "FALSE_POSITIVE", "NEEDS_FOLLOW_UP"}
    REVIEW_PRIORITY_BY_SEVERITY = {
        "CRITICAL": "URGENT_HUMAN_REVIEW",
        "HIGH": "PROMPT_HUMAN_REVIEW",
        "MEDIUM": "STANDARD_HUMAN_REVIEW",
        "LOW": "ROUTINE_HUMAN_REVIEW",
        "INFO": "ROUTINE_HUMAN_REVIEW",
    }
    MAX_DETAILS_LENGTH = 2000
    MAX_BATCH_SIZE = 500

    def __init__(self, repository=None):
        self.logger = setup_logger("MistyCare.SafetyEventService")
        self.repository = repository or SafetyEventRepository()

    def record_observation(
        self,
        event_type,
        severity,
        confidence,
        source,
        details=None,
        observed_at=None,
    ):
        """Persist an observation in NEEDS_REVIEW state regardless of confidence."""
        try:
            event_type = self._choice(event_type, self.EVENT_TYPES, "event_type")
            severity = self._choice(severity, self.SEVERITIES, "severity")
            if (
                not isinstance(confidence, (int, float))
                or isinstance(confidence, bool)
                or not math.isfinite(confidence)
                or not 0 <= confidence <= 1
            ):
                raise ValueError("confidence must be a finite number from 0 to 1.")
            source = self._validate_text(source, "source", 100)
            if details is not None:
                details = self._validate_text(details, "details", self.MAX_DETAILS_LENGTH)
            observed_at = self._as_utc(observed_at) if observed_at is not None else datetime.now(timezone.utc)
            event = self.repository.create({
                "event_type": event_type,
                "severity": severity,
                "confidence": float(confidence),
                "source": source,
                "details": details,
                "observed_at": observed_at,
                "status": "NEEDS_REVIEW",
            })
            self.logger.info(
                "Safety observation recorded for review. ID: %s; type: %s; severity: %s.",
                event["id"],
                event_type,
                severity,
            )
            return {"success": True, "event": event, "emergency_confirmed": False}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "error": str(exc)}

    def get_event(self, event_id):
        try:
            self._validate_id(event_id)
            event = self.repository.get(event_id)
            if event is None:
                return {"success": False, "error": "Safety event was not found."}
            return {"success": True, "event": event}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "error": str(exc)}

    def triage_event(self, event_id):
        """Recommend human review priority without verifying an event or alerting."""
        result = self.get_event(event_id)
        if not result.get("success"):
            return result
        event = result["event"]
        if event.get("review_outcome") == "FALSE_POSITIVE":
            priority = "NO_FURTHER_REVIEW"
        elif event.get("review_outcome") == "NEEDS_FOLLOW_UP":
            priority = "FOLLOW_UP_REQUIRED"
        elif event.get("review_outcome") == "CONFIRMED":
            priority = "HUMAN_REVIEWED"
        else:
            priority = self.REVIEW_PRIORITY_BY_SEVERITY.get(event.get("severity"), "STANDARD_HUMAN_REVIEW")
        simulated = event.get("source") == "SIMULATED_USER_INPUT"
        return {
            "success": True,
            "event_id": event["id"],
            "review_priority": priority,
            "event_status": event["status"],
            "review_outcome": event.get("review_outcome"),
            "confidence_is_not_verification": True,
            "simulated_input": simulated,
            "external_alert_sent": False,
            "emergency_confirmed": False,
        }

    def list_events(self, limit=100, status=None, start_at=None, end_at=None):
        try:
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_BATCH_SIZE:
                raise ValueError("limit must be an integer from 1 to 500.")
            if status is not None:
                status = self._choice(
                    status,
                    {"NEEDS_REVIEW", "FOLLOW_UP", "REVIEWED", "ACKNOWLEDGED", "DISMISSED", "CLOSED"},
                    "status",
                )
            start_at = self._as_utc(start_at) if start_at is not None else None
            end_at = self._as_utc(end_at) if end_at is not None else None
            if start_at is not None and end_at is not None and start_at > end_at:
                raise ValueError("start_at must be earlier than or equal to end_at.")
            events = self.repository.list(limit, status, start_at, end_at)
            return {"success": True, "events": events, "count": len(events)}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "events": [], "error": str(exc)}

    def review_event(self, event_id, outcome, reviewer, note=None, reviewed_at=None):
        """Record an explicit human review decision; no automatic alert is sent."""
        try:
            self._validate_id(event_id)
            outcome = self._choice(outcome, self.REVIEW_OUTCOMES, "outcome")
            reviewer = self._validate_text(reviewer, "reviewer", 100)
            if note is not None:
                note = self._validate_text(note, "note", 500)
            reviewed_at = self._as_utc(reviewed_at) if reviewed_at is not None else datetime.now(timezone.utc)
            event = self.repository.review(
                event_id,
                outcome,
                actor=reviewer,
                note=note,
                reviewed_at=reviewed_at,
            )
            if event is None:
                return {"success": False, "error": "Safety event was not found or is closed."}
            return {"success": True, "event": event}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "error": str(exc)}

    def acknowledge_event(self, event_id, actor, note=None):
        """Acknowledge review/receipt without asserting that a threat is confirmed."""
        return self._change_status(event_id, "ACKNOWLEDGED", actor, note)

    def close_event(self, event_id, actor, note=None):
        """Close a reviewed event while retaining its audit history."""
        event_result = self.get_event(event_id)
        if not event_result.get("success"):
            return event_result
        if event_result["event"].get("review_outcome") is None:
            return {"success": False, "error": "Review the event before closing it."}
        return self._change_status(event_id, "CLOSED", actor, note)

    def get_audit_history(self, event_id):
        try:
            self._validate_id(event_id)
            history = self.repository.audit(event_id)
            if history is None:
                return {"success": False, "error": "Safety event was not found."}
            return {"success": True, "history": history}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "history": [], "error": str(exc)}

    def delete_event(self, event_id):
        """Delete an event and its audit history for explicit retention management."""
        try:
            self._validate_id(event_id)
            if not self.repository.delete(event_id):
                return {"success": False, "error": "Safety event was not found."}
            return {"success": True, "event_id": event_id, "deleted": True}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "error": str(exc)}

    def _change_status(self, event_id, status, actor, note):
        try:
            self._validate_id(event_id)
            actor = self._validate_text(actor, "actor", 100)
            if note is not None:
                note = self._validate_text(note, "note", 500)
            event = self.repository.change_status(event_id, status, actor, note)
            if event is None:
                return {"success": False, "error": "Safety event was not found or cannot change state."}
            return {"success": True, "event": event}
        except Exception as exc:
            handle_error("SafetyEventService", exc)
            return {"success": False, "error": str(exc)}

    @staticmethod
    def _choice(value, choices, field_name):
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a supported string value.")
        normalized = value.strip().upper()
        if normalized not in choices:
            raise ValueError(f"Unsupported {field_name}.")
        return normalized

    @staticmethod
    def _validate_text(value, field_name, max_length):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
            raise ValueError(f"{field_name} must be non-empty text of at most {max_length} characters.")
        return value.strip()

    @staticmethod
    def _validate_id(event_id):
        if not isinstance(event_id, int) or isinstance(event_id, bool) or event_id < 1:
            raise ValueError("Safety event ID must be a positive integer.")

    @staticmethod
    def _as_utc(value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be a timezone-aware datetime.")
        return value.astimezone(timezone.utc)

    def get_status(self):
        return {
            "module": "SafetyEventService",
            "repository_available": self.repository is not None,
            "automatic_emergency_notifications": False,
        }
