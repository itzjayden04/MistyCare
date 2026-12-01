"""Persistence and metadata audits for consent-confirmed familiarity aliases."""

from database.schema import DataManagementAudit, FamiliarPerson
from database.session_manager import transactional_session


class FamiliarPersonRepository:
    @staticmethod
    def _serialize(record):
        return {
            "id": record.id,
            "alias": record.alias,
            "consent_confirmed": record.consent_confirmed,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
        }

    @staticmethod
    def _audit(session, action, record_id=None):
        session.add(DataManagementAudit(
            action=action,
            entity_type="PROFILE",
            entity_id=record_id,
            actor="LOCAL_API",
        ))

    def list(self):
        with transactional_session() as session:
            rows = session.query(FamiliarPerson).order_by(FamiliarPerson.id.asc()).all()
            self._audit(session, "PERSON_FAMILIARITY_READ")
            return [self._serialize(row) for row in rows]

    def save(self, alias):
        with transactional_session() as session:
            row = session.query(FamiliarPerson).filter(FamiliarPerson.alias == alias).one_or_none()
            if row is None:
                row = FamiliarPerson(alias=alias, consent_confirmed=True)
                session.add(row)
                session.flush()
            else:
                row.consent_confirmed = True
            self._audit(session, "PERSON_FAMILIARITY_SAVE", row.id)
            session.flush()
            return self._serialize(row)

    def get(self, record_id):
        with transactional_session() as session:
            row = session.get(FamiliarPerson, record_id)
            if row is None:
                return None
            self._audit(session, "PERSON_FAMILIARITY_READ", record_id)
            return self._serialize(row)

    def delete(self, record_id):
        with transactional_session() as session:
            row = session.get(FamiliarPerson, record_id)
            if row is None:
                return False
            session.delete(row)
            self._audit(session, "PERSON_FAMILIARITY_DELETE", record_id)
            return True
