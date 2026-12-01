"""Speech output orchestration using the configured robot interface."""

from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class SpeechOutputService:
    """Send validated text to Misty's native speech capability.

    In development this routes to ``MistySimulation.speak``. A hardware
    implementation can use the same RobotInterface contract when authorized.
    """

    MAX_TEXT_LENGTH = 4000

    def __init__(self, robot=None):
        self.logger = setup_logger("MistyCare.SpeechOutput")
        self.robot = robot
        self.initialized = callable(getattr(robot, "speak", None))

    def initialize(self, robot=None):
        """Bind a robot backend. Connection lifecycle remains application-owned."""
        if robot is not None:
            self.robot = robot
        if self.robot is None or not callable(getattr(self.robot, "speak", None)):
            self.initialized = False
            return {"success": False, "error": "Robot speech backend is unavailable."}
        self.initialized = True
        self.logger.info("Speech output service initialized.")
        return {"success": True, "message": "Speech output service initialized."}

    def speak(self, text):
        """Request speech output without logging the text itself."""
        if not self.initialized or self.robot is None:
            return {"success": False, "error": "Speech output service is not initialized."}
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "error": "Speech text must be a non-empty string."}

        normalized_text = text.strip()
        if len(normalized_text) > self.MAX_TEXT_LENGTH:
            return {"success": False, "error": "Speech text exceeds the configured length limit."}

        try:
            accepted = self.robot.speak(normalized_text)
            if accepted is not True:
                self.logger.warning("Robot backend did not accept speech output.")
                return {"success": False, "error": "Robot backend rejected speech output."}
            self.logger.info("Speech output accepted. Characters: %s", len(normalized_text))
            return {"success": True, "characters": len(normalized_text)}
        except Exception:
            # Do not forward backend exception text; it may contain the utterance.
            handle_error(
                "SpeechOutput",
                RuntimeError("Robot speech backend raised an exception.")
            )
            return {"success": False, "error": "Speech output failed."}

    def get_status(self):
        return {
            "module": "SpeechOutputService",
            "initialized": self.initialized,
            "robot_backend_available": self.robot is not None,
        }

    def shutdown(self):
        self.initialized = False
        self.logger.info("Speech output service shut down.")
        return {"success": True, "message": "Speech output service shut down."}
