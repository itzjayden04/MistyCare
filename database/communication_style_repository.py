"""Persistence and metadata audit for explicit communication style settings."""

from database.schema import CommunicationStyleSetting, DataManagementAudit
from database.session_manager import transactional_session


class CommunicationStyleRepository:
    SETTING_ID = 1

    @staticmethod
    def _audit(session, action):
        session.add(DataManagementAudit(
            action=action,
            entity_type="PROFILE",
            entity_id=CommunicationStyleRepository.SETTING_ID,
            actor="LOCAL_API",
        ))

    @staticmethod
    def _as_dict(setting):
        if setting is None:
            return {"enabled": False, "tone": "WARM", "verbosity": "STANDARD"}
        return {"enabled": setting.enabled, "tone": setting.tone, "verbosity": setting.verbosity}

    def get(self, audit_action="COMMUNICATION_STYLE_READ"):
        with transactional_session() as session:
            setting = session.get(CommunicationStyleSetting, self.SETTING_ID)
            result = self._as_dict(setting)
            self._audit(session, audit_action)
            return result

    def save(self, enabled, tone, verbosity):
        with transactional_session() as session:
            setting = session.get(CommunicationStyleSetting, self.SETTING_ID)
            if setting is None:
                setting = CommunicationStyleSetting(id=self.SETTING_ID)
                session.add(setting)
            setting.enabled = enabled
            setting.tone = tone
            setting.verbosity = verbosity
            self._audit(session, "COMMUNICATION_STYLE_SAVE")
            session.flush()
            return self._as_dict(setting)
