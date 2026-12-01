"""Persistence for opted-in proactive engagement policy and send history."""

from datetime import timedelta, timezone

from database.schema import (
    ConversationMessage,
    DataManagementAudit,
    ProactiveEngagementEvent,
    ProactiveEngagementSetting,
)
from database.session_manager import transactional_session


class ProactiveEngagementRepository:
    SETTING_ID = 1
    EVENT_STATUSES = {"CLAIMED", "DISPATCHED", "FAILED"}

    @staticmethod
    def _as_utc(value):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    def _settings_dict(setting):
        if setting is None:
            return {
                "enabled": False,
                "interval_minutes": 240,
                "daily_limit": 2,
                "start_local": "10:00",
                "end_local": "20:00",
                "updated_at": None,
            }
        return {
            "enabled": setting.enabled,
            "interval_minutes": setting.interval_minutes,
            "daily_limit": setting.daily_limit,
            "start_local": setting.start_local,
            "end_local": setting.end_local,
            "updated_at": ProactiveEngagementRepository._as_utc(setting.updated_at),
        }

    @staticmethod
    def _record_audit(session, action):
        session.add(DataManagementAudit(
            action=action,
            entity_type="PROFILE",
            entity_id=ProactiveEngagementRepository.SETTING_ID,
            actor="LOCAL_API",
        ))

    def get_settings(self, audit=False):
        with transactional_session() as session:
            setting = session.get(ProactiveEngagementSetting, self.SETTING_ID)
            result = self._settings_dict(setting)
            if audit:
                self._record_audit(session, "PROACTIVE_SETTINGS_READ")
            return result

    def save_settings(self, enabled, interval_minutes, daily_limit, start_local, end_local):
        with transactional_session() as session:
            setting = session.get(ProactiveEngagementSetting, self.SETTING_ID)
            if setting is None:
                setting = ProactiveEngagementSetting(id=self.SETTING_ID)
                session.add(setting)
            setting.enabled = enabled
            setting.interval_minutes = interval_minutes
            setting.daily_limit = daily_limit
            setting.start_local = start_local
            setting.end_local = end_local
            self._record_audit(session, "PROACTIVE_SETTINGS_SAVE")
            session.flush()
            return self._settings_dict(setting)

    def claim_due(self, now_utc, local_day_start_utc, interval_minutes,
                  daily_limit, within_window, presence_available, quiet_hours_active):
        """Claim at most one check-in if every opt-in and rate gate is satisfied."""
        with transactional_session() as session:
            setting = session.get(ProactiveEngagementSetting, self.SETTING_ID)
            settings = self._settings_dict(setting)
            if not settings["enabled"]:
                return {"claimed": False, "reason": "DISABLED"}
            if not presence_available:
                return {"claimed": False, "reason": "PRESENCE_UNKNOWN"}
            if quiet_hours_active:
                return {"claimed": False, "reason": "QUIET_HOURS"}
            if not within_window:
                return {"claimed": False, "reason": "OUTSIDE_SCHEDULE"}

            last_event = session.query(ProactiveEngagementEvent).order_by(
                ProactiveEngagementEvent.id.desc()
            ).first()
            interval = timedelta(minutes=interval_minutes)
            if last_event is not None:
                last_at = self._as_utc(last_event.created_at)
                if last_at is not None and now_utc - last_at < interval:
                    return {"claimed": False, "reason": "MINIMUM_INTERVAL"}
            else:
                enabled_at = settings["updated_at"]
                if enabled_at is not None and now_utc - enabled_at < interval:
                    return {"claimed": False, "reason": "INITIAL_INTERVAL"}

            last_user_message = session.query(ConversationMessage).filter(
                ConversationMessage.role == "USER"
            ).order_by(ConversationMessage.id.desc()).first()
            if last_user_message is not None:
                user_activity_at = self._as_utc(last_user_message.created_at)
                if user_activity_at is not None and now_utc - user_activity_at < interval:
                    return {"claimed": False, "reason": "RECENT_USER_ACTIVITY"}

            daily_count = session.query(ProactiveEngagementEvent).filter(
                ProactiveEngagementEvent.created_at >= local_day_start_utc,
                ProactiveEngagementEvent.status.in_(self.EVENT_STATUSES),
            ).count()
            if daily_count >= daily_limit:
                return {"claimed": False, "reason": "DAILY_LIMIT"}

            event = ProactiveEngagementEvent(
                event_type="GENTLE_CHECK_IN",
                status="CLAIMED",
            )
            session.add(event)
            session.flush()
            return {"claimed": True, "event_id": event.id, "reason": "DUE"}

    def complete_event(self, event_id, status_value):
        if status_value not in {"DISPATCHED", "FAILED"}:
            raise ValueError("Unsupported proactive event status.")
        with transactional_session() as session:
            event = session.get(ProactiveEngagementEvent, event_id)
            if event is None or event.status != "CLAIMED":
                return False
            event.status = status_value
            session.flush()
            return True

    def list_events(self, limit=50):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValueError("limit must be an integer from 1 to 200.")
        with transactional_session() as session:
            events = session.query(ProactiveEngagementEvent).order_by(
                ProactiveEngagementEvent.id.desc()
            ).limit(limit).all()
            return [
                {
                    "id": event.id,
                    "event_type": event.event_type,
                    "status": event.status,
                    "created_at": event.created_at,
                }
                for event in events
            ]
