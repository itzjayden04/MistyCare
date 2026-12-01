"""Persistence for the single local quiet-hours preference."""

from database.schema import QuietHoursSetting
from database.session_manager import transactional_session


class QuietHoursRepository:
    SETTING_ID = 1

    def get(self):
        with transactional_session() as session:
            setting = session.get(QuietHoursSetting, self.SETTING_ID)
            if setting is None:
                return {"enabled": False, "start_local": "22:00", "end_local": "07:00"}
            return {
                "enabled": setting.enabled,
                "start_local": setting.start_local,
                "end_local": setting.end_local,
            }

    def save(self, enabled, start_local, end_local):
        with transactional_session() as session:
            setting = session.get(QuietHoursSetting, self.SETTING_ID)
            if setting is None:
                setting = QuietHoursSetting(id=self.SETTING_ID)
                session.add(setting)
            setting.enabled = enabled
            setting.start_local = start_local
            setting.end_local = end_local
            session.flush()
            return {
                "enabled": setting.enabled,
                "start_local": setting.start_local,
                "end_local": setting.end_local,
                "updated_at": setting.updated_at,
            }
