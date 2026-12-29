"""Application runtime history service for reporting observed uptime."""

import uuid
from datetime import datetime, timezone

from database.runtime_session_repository import RuntimeSessionRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class RuntimeHistoryService:
    """Record application starts and clean shutdowns for aggregate reporting."""

    def __init__(self, repository=None):
        self.logger = setup_logger("AIstyCARE.RuntimeHistory")
        self.repository = repository or RuntimeSessionRepository()
        self.run_id = uuid.uuid4().hex
        self.started = False

    def start(self):
        if self.started:
            return {"success": True, "already_started": True}
        try:
            self.repository.start(self.run_id, datetime.now(timezone.utc))
            self.started = True
            return {"success": True, "run_id": self.run_id}
        except Exception as exc:
            handle_error("RuntimeHistory", exc)
            return {"success": False, "error": "Runtime history could not be started."}

    def stop(self):
        if not self.started:
            return {"success": True, "already_stopped": True}
        try:
            stored = self.repository.stop(self.run_id, datetime.now(timezone.utc))
            self.started = False
            return {"success": stored, "recorded": stored}
        except Exception as exc:
            handle_error("RuntimeHistory", exc)
            return {"success": False, "error": "Runtime shutdown history could not be recorded."}

    def get_status(self):
        return {
            "module": "RuntimeHistoryService",
            "available": self.repository is not None,
            "recording": self.started,
            "estimates_exclude_unknown_interrupted_intervals": True,
        }
