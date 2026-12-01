"""Persistence and metadata auditing for allowlisted topic preferences."""

import json

from database.schema import DataManagementAudit, TopicPreferenceSetting
from database.session_manager import transactional_session


class TopicPreferenceRepository:
    SETTING_ID = 1

    @staticmethod
    def _audit(session, action):
        session.add(DataManagementAudit(
            action=action,
            entity_type="PROFILE",
            entity_id=TopicPreferenceRepository.SETTING_ID,
            actor="LOCAL_API",
        ))

    @staticmethod
    def _serialize(setting):
        if setting is None:
            return {"enabled": False, "topics": []}
        return {"enabled": setting.enabled, "topics": json.loads(setting.topics_json)}

    def get(self, audit_action="TOPIC_PROFILE_READ"):
        with transactional_session() as session:
            setting = session.get(TopicPreferenceSetting, self.SETTING_ID)
            result = self._serialize(setting)
            self._audit(session, audit_action)
            return result

    def save(self, enabled, topics):
        with transactional_session() as session:
            setting = session.get(TopicPreferenceSetting, self.SETTING_ID)
            if setting is None:
                setting = TopicPreferenceSetting(id=self.SETTING_ID)
                session.add(setting)
            setting.enabled = enabled
            setting.topics_json = json.dumps(topics, separators=(",", ":"))
            self._audit(session, "TOPIC_PROFILE_SAVE")
            session.flush()
            return self._serialize(setting)
