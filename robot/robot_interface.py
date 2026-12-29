"""
AIstyCARE - Robot Interface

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
    Abstract interface for AIstyCARE robot operations.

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

    # Head and arm gestures (owner requirement 6: human-like reactions).
    HEAD_LIMITS = {"pitch": (-25, 20), "roll": (-30, 30), "yaw": (-60, 60)}  # degrees
    ARM_LIMITS = (-29, 90)  # degrees: -29 is fully raised, 90 is down by the side

    EXPRESSIONS = {"NEUTRAL", "HAPPY", "LOVE", "SLEEPY", "CURIOUS", "PANIC", "WORRIED", "SAD", "SURPRISED"}

    def set_led_pattern(self, rgb, rgb2, pattern: str, period_ms: int) -> bool:
        """Animated LED (BREATHE / BLINK) when the backend supports it."""
        return False

    def get_clearance(self, direction: str):
        """Free distance in metres in front ("front") or behind ("back"), or None if unknown."""
        return None

    def move_head(self, pitch: float, roll: float, yaw: float) -> bool:
        """Move the head when the backend supports it (values are clamped)."""
        return False

    def move_arms(self, left: float, right: float) -> bool:
        """Move the arms when the backend supports it (values are clamped)."""
        return False

    @classmethod
    def clamp_head(cls, pitch, roll, yaw):
        values = {"pitch": pitch, "roll": roll, "yaw": yaw}
        return {k: max(lo, min(hi, float(values[k]))) for k, (lo, hi) in cls.HEAD_LIMITS.items()}

    @classmethod
    def clamp_arm(cls, value):
        lo, hi = cls.ARM_LIMITS
        return max(lo, min(hi, float(value)))

    def set_expression(self, expression: str) -> bool:
        """Set a named face expression when the backend supports it."""
        return False

    # Misty's own built-in actions, images and sounds (names in robot/builtins.py).
    def play_action(self, name: str) -> bool:
        """Start a built-in action (face, light, head and arms) when the backend has it."""
        return False

    def show_image(self, name: str) -> bool:
        """Show a built-in image on the face screen when the backend has it."""
        return False

    def play_sound(self, name: str) -> bool:
        """Play a built-in sound when the backend has it."""
        return False

    # --------------------------------------
    # STATUS
    # --------------------------------------

    @abstractmethod
    def get_status(self) -> dict:
        pass
