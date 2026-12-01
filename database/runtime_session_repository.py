"""Persist application lifecycle intervals and aggregate observed uptime."""

from database.schema import RuntimeSession
from database.session_manager import transactional_session


class RuntimeSessionRepository:
    """Track cleanly observed runtime intervals without guessing crash downtime."""

    def start(self, run_id, started_at):
        with transactional_session() as session:
            session.query(RuntimeSession).filter(
                RuntimeSession.status == "RUNNING"
            ).update({RuntimeSession.status: "INTERRUPTED"}, synchronize_session=False)
            record = RuntimeSession(
                run_id=run_id,
                status="RUNNING",
                started_at=started_at,
                ended_at=None,
            )
            session.add(record)
        return True

    def stop(self, run_id, ended_at):
        with transactional_session() as session:
            record = session.query(RuntimeSession).filter_by(
                run_id=run_id,
                status="RUNNING",
            ).first()
            if record is None:
                return False
            record.status = "STOPPED"
            record.ended_at = ended_at
        return True

