"""
MistyCare - Robot Interface

Defines the standardized interface for robot operations.
Both simulation and real robot implementations
will follow this interface.
"""

from abc import ABC, abstractmethod


# ==========================================
# ROBOT INTERFACE
# ==========================================

class RobotInterface(ABC):

    """
    Abstract interface for MistyCare robot operations.

    All robot implementations must provide
    the required methods defined here.
    """

    # --------------------------------------
    # CONNECTION
    # --------------------------------------

    @abstractmethod
    def connect(self) -> bool:
        pass

    @abstractmethod
    def disconnect(self) -> bool:
        pass

    # --------------------------------------
    # MOVEMENT
    # --------------------------------------

    @abstractmethod
    def move(self, linear_velocity: float, angular_velocity: float) -> bool:
        pass

    @abstractmethod
    def stop(self) -> bool:
        pass

    # --------------------------------------
    # SPEECH
    # --------------------------------------

    @abstractmethod
    def speak(self, text: str) -> bool:
        pass

    # --------------------------------------
    # LED
    # --------------------------------------

    @abstractmethod
    def set_led(self, red: int, green: int, blue: int) -> bool:
        pass

    def set_voice(self, speech_rate: float, pitch: float, volume: int) -> bool:
        """Apply voice settings when the backend supports them (roadmap 7.2)."""
        return False

    def stop_speaking(self) -> bool:
        """Stop current speech playback when the backend supports it."""
        return False

    def set_expression(self, expression: str) -> bool:
        """Set a named face expression when the backend supports it."""
        return False

    # --------------------------------------
    # STATUS
    # --------------------------------------

    @abstractmethod
    def get_status(self) -> dict:
        pass
