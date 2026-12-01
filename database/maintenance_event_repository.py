"""Persist allowlisted maintenance action metadata."""

from database.database import SessionLocal
from database.schema import MaintenanceEvent


class MaintenanceEventRepository:
    ALLOWED_ACTIONS = {"DATABASE_BACKUP", "DATABASE_BACKUP_VERIFY"}
    ALLOWED_OUTCOMES = {"COMPLETED", "FAILED"}
    RETENTION_LIMIT = 5000

    def record(self, action, outcome):
        if action not in self.ALLOWED_ACTIONS or outcome not in self.ALLOWED_OUTCOMES:
            return False
        session = SessionLocal()
        try:
            session.add(MaintenanceEvent(action=action, outcome=outcome))
            session.flush()
            # Delete everything older than the newest RETENTION_LIMIT rows.
            cutoff = session.query(MaintenanceEvent.id).order_by(
                MaintenanceEvent.id.desc()
            ).offset(self.RETENTION_LIMIT - 1).limit(1).scalar()
            if cutoff is not None:
                session.query(MaintenanceEvent).filter(
                    MaintenanceEvent.id < cutoff
                ).delete(synchronize_session=False)
            session.commit()
            return True
        except Exception:
            session.rollback()
            return False
        finally:
            session.close()

    def get_status(self):
        return {
            "module": "MaintenanceEventRepository",
            "available": True,
            "retention_limit": self.RETENTION_LIMIT,
            "tracked_actions": sorted(self.ALLOWED_ACTIONS),
        }

    def list_recent(self, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500.")
        session = SessionLocal()
        try:
            records = session.query(MaintenanceEvent).order_by(
                MaintenanceEvent.id.desc()
            ).limit(limit).all()
            return [
                {
                    "id": item.id,
                    "action": item.action,
                    "outcome": item.outcome,
                    "created_at": item.created_at.isoformat(),
                }
                for item in records
            ]
        finally:
            session.close()
