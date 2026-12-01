"""Persistence for the local night-monitoring policy."""

from database.schema import NightMonitoringSetting
from database.session_manager import transactional_session


class NightMonitoringRepository:
    SETTING_ID = 1

    @staticmethod
    def _serialize(row):
        if row is None:
            return {
                "enabled": False,
                "start_local": "22:00",
                "end_local": "07:00",
                "alert_on_movement": True,
                "alert_on_presence": True,
            }
        return {
            "enabled": row.enabled,
            "start_local": row.start_local,
            "end_local": row.end_local,
            "alert_on_movement": row.alert_on_movement,
            "alert_on_presence": row.alert_on_presence,
        }

    def get(self):
        with transactional_session() as session:
            return self._serialize(session.get(NightMonitoringSetting, self.SETTING_ID))

    def save(self, enabled, start_local, end_local, alert_on_movement, alert_on_presence):
        with transactional_session() as session:
            setting = session.get(NightMonitoringSetting, self.SETTING_ID)
            if setting is None:
                setting = NightMonitoringSetting(id=self.SETTING_ID)
                session.add(setting)
            setting.enabled = enabled
            setting.start_local = start_local
            setting.end_local = end_local
            setting.alert_on_movement = alert_on_movement
            setting.alert_on_presence = alert_on_presence
            session.flush()
            return {**self._serialize(setting), "updated_at": setting.updated_at}
