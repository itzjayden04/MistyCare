"""Persist privacy-safe diagnostic event metadata."""

import uuid
from datetime import datetime, timezone

from database.schema import DiagnosticEvent
from database.database import SessionLocal


class DiagnosticEventRepository:
    """Store and query diagnostic metadata without exception messages/traces."""

    RETENTION_LIMIT = 5000

    def __init__(self):
        self._process_id = uuid.uuid4().hex

    def record(self, event):
        if not isinstance(event, dict):
            return False
        try:
            source_id = f"{self._process_id}:{event.get('id')}"
            session = SessionLocal()
            try:
                session.add(DiagnosticEvent(
                    source_id=source_id,
                    occurred_at=event.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                    kind=event.get("kind", "UNKNOWN"),
                    module=event.get("module", "UNKNOWN"),
                    status=event.get("status", "UNKNOWN"),
                    error_type=event.get("error_type"),
                ))
                session.flush()
                # Delete everything older than the newest RETENTION_LIMIT rows.
                cutoff = session.query(DiagnosticEvent.id).order_by(
                    DiagnosticEvent.id.desc()
                ).offset(self.RETENTION_LIMIT - 1).limit(1).scalar()
                if cutoff is not None:
                    session.query(DiagnosticEvent).filter(
                        DiagnosticEvent.id < cutoff
                    ).delete(synchronize_session=False)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
            return True
        except Exception:
            # Diagnostic persistence must never recursively emit diagnostics.
            return False

    def list_recent(self, limit=100, module=None, kind=None):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500.")
        query = DiagnosticEvent
        session = SessionLocal()
        try:
            statement = session.query(query)
            if module:
                statement = statement.filter(query.module == module)
            if kind:
                statement = statement.filter(query.kind == kind)
            records = statement.order_by(query.id.desc()).limit(limit).all()
            return [
                {
                    "id": item.id,
                    "timestamp": item.occurred_at,
                    "kind": item.kind,
                    "module": item.module,
                    "status": item.status,
                    "error_type": item.error_type,
                }
                for item in records
            ]
        finally:
            session.close()

    def get_status(self):
        return {
            "module": "DiagnosticEventRepository",
            "available": True,
            "persistent": True,
            "retention_limit": self.RETENTION_LIMIT,
            "stored_fields": ["timestamp", "kind", "module", "status", "error_type"],
            "free_form_messages_stored": False,
        }
