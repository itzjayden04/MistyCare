"""Opt-in contextual adaptation from user-selected topic tags."""

from database.topic_preference_repository import TopicPreferenceRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class TopicPreferenceService:
    TOPICS = {
        "FAMILY", "HEALTH_WELLNESS", "HOBBIES", "DAILY_ROUTINE",
        "FOOD", "MUSIC", "TRAVEL", "TECHNOLOGY", "GENERAL",
    }

    def __init__(self, repository=None):
        self.logger = setup_logger("MistyCare.TopicPreferences")
        self.repository = repository or TopicPreferenceRepository()

    def get_settings(self):
        try:
            return {"success": True, "settings": self.repository.get()}
        except Exception:
            handle_error("TopicPreferences", RuntimeError("Topic preferences could not be loaded."))
            return {"success": False, "error": "Topic preferences are unavailable."}

    def update_settings(self, enabled, topics):
        if not isinstance(enabled, bool):
            return {"success": False, "error": "enabled must be a boolean."}
        normalized = self._normalize_topics(topics)
        if normalized is None:
            return {"success": False, "error": "Topics must be a unique list of supported tags."}
        if enabled and not normalized:
            return {"success": False, "error": "Select at least one topic when topic adaptation is enabled."}
        try:
            return {"success": True, "settings": self.repository.save(enabled, normalized)}
        except Exception:
            handle_error("TopicPreferences", RuntimeError("Topic preferences could not be saved."))
            return {"success": False, "error": "Topic preferences could not be saved."}

    def get_prompt_profile(self):
        try:
            settings = self.repository.get(audit_action="TOPIC_PROFILE_APPLIED")
            if settings["enabled"] is not True:
                return None
            topics = self._normalize_topics(settings.get("topics"))
            if not topics:
                handle_error("TopicPreferences", RuntimeError("Stored topic preferences are invalid."))
                return None
            return {"enabled": True, "topics": topics}
        except Exception:
            handle_error("TopicPreferences", RuntimeError("Topic preferences could not be applied."))
            return None

    @classmethod
    def _normalize_topics(cls, topics):
        if not isinstance(topics, list) or len(topics) > len(cls.TOPICS):
            return None
        if any(not isinstance(topic, str) or topic.strip().upper() not in cls.TOPICS for topic in topics):
            return None
        normalized = [topic.strip().upper() for topic in topics]
        if len(set(normalized)) != len(normalized):
            return None
        return sorted(normalized)

    def get_status(self):
        return {
            "module": "TopicPreferenceService",
            "available": self.repository is not None,
            "supported_topics": sorted(self.TOPICS),
            "opt_in_required": True,
        }
