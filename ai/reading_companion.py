"""Reading companion orchestration using existing session/chat/speech services."""


class ReadingCompanionService:
    """Provide read-aloud and discussion without storing supplied reading text."""

    MAX_TEXT_LENGTH = 4000

    def __init__(self, companion_service=None):
        self.companion_service = companion_service

    def start_session(self, title=None):
        if self.companion_service is None:
            return {"success": False, "error": "Companion service is unavailable."}
        return self.companion_service.start_session(title or "Reading companion session")

    def read_aloud(self, text):
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "error": "Reading text must be non-empty."}
        text = text.strip()
        if len(text) > self.MAX_TEXT_LENGTH:
            return {"success": False, "error": "Reading text exceeds the 4000 character limit."}
        if self.companion_service is None:
            return {"success": False, "error": "Companion service is unavailable."}
        result = self.companion_service.read_aloud(text)
        if result.get("success"):
            result["text_retained"] = False
        return result

    def discuss(self, question, session_id=None, speak_response=False):
        if not isinstance(question, str) or not question.strip():
            return {"success": False, "error": "Discussion question must be non-empty."}
        if len(question) > 20000:
            return {"success": False, "error": "Discussion question exceeds the character limit."}
        if not isinstance(speak_response, bool):
            return {"success": False, "error": "speak_response must be a boolean."}
        if self.companion_service is None:
            return {"success": False, "error": "Companion service is unavailable."}
        return self.companion_service.chat(
            question.strip(),
            conversation_id=session_id,
            speak_response=speak_response,
        )

    def end_session(self, session_id):
        if self.companion_service is None:
            return {"success": False, "error": "Companion service is unavailable."}
        return self.companion_service.end_session(session_id)

    def get_session_summary(self, session_id):
        if self.companion_service is None:
            return {"success": False, "error": "Companion service is unavailable."}
        return self.companion_service.get_session_summary(session_id)

    def get_status(self):
        return {
            "module": "ReadingCompanionService",
            "available": self.companion_service is not None,
            "max_read_aloud_characters": self.MAX_TEXT_LENGTH,
            "read_aloud_text_persisted": False,
        }
