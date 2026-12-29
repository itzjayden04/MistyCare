"""
AIstyCARE - Robot Simulation

Simulates Misty 2 robot operations
without requiring physical hardware.
"""
import math

from robot.builtins import ACTIONS, IMAGES, SOUNDS
from robot.robot_interface import RobotInterface
from monitoring.logger import setup_logger
from monitoring.health_check import report_health



# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("AIstyCARE.RobotSimulation")


# ==========================================
# ROBOT SIMULATION
# ==========================================

class MistySimulation(RobotInterface):

    """
    Simulated implementation of Misty 2.

    This class allows AIstyCARE to test robot
    operations without physical hardware.
    """

    def __init__(self):

        self.connected = False
        self.moving = False
        self.current_speech = None
        self.expression = "NEUTRAL"
        self.voice = {"speech_rate": 1.0, "pitch": 1.0, "volume": 80}
        self.head = {"pitch": 0.0, "roll": 0.0, "yaw": 0.0}
        self.clearance = {"front": 2.0, "back": 2.0}  # simulated free space (metres)
        self.arms = {"left": 90.0, "right": 90.0}

        self.velocity = {
            "linear": 0.0,
            "angular": 0.0
        }

        self.led_color = {
            "red": 0,
            "green": 0,
            "blue": 0
        }

        logger.info("Misty simulation initialized.")

    # ======================================
    # CONNECTION
    # ======================================

    def connect(self) -> bool:

        self.connected = True

        logger.info("Simulated Misty connection established.")

        report_health(
            module_name="RobotSimulation",
            status="HEALTHY",
            message="Simulation is connected."
        )

        return True

    def disconnect(self) -> bool:

        self.stop()

        self.connected = False

        logger.info("Simulated Misty disconnected.")

        report_health(
            module_name="RobotSimulation",
            status="WARNING",
            message="Simulation is disconnected."
        )

        return True

    # ======================================
    # MOVEMENT
    # ======================================

    def move(
        self,
        linear_velocity: float,
        angular_velocity: float
    ) -> bool:

        if not self.connected:

            logger.warning(
                "Movement rejected. Simulation is disconnected."
            )

            return False

        # ----------------------------------
        # INPUT TYPE VALIDATION
        # ----------------------------------

        if not isinstance(
            linear_velocity, (int, float)
        ) or isinstance(linear_velocity, bool):

            logger.error(
                "Linear velocity must be a numeric value."
            )

            return False

        if not isinstance(
            angular_velocity, (int, float)
        ) or isinstance(angular_velocity, bool):

            logger.error(
                "Angular velocity must be a numeric value."
            )

            return False

        # ----------------------------------
        # FINITE VALUE VALIDATION
        # ----------------------------------

        if not math.isfinite(linear_velocity):

            logger.error(
                "Linear velocity must be finite."
            )

            return False

        if not math.isfinite(angular_velocity):

            logger.error(
                "Angular velocity must be finite."
            )

            return False

        # ----------------------------------
        # MOVEMENT SAFETY LIMITS
        # ----------------------------------

        MAX_LINEAR_VELOCITY = 1.0
        MAX_ANGULAR_VELOCITY = 1.0

        if not (
            -MAX_LINEAR_VELOCITY
            <= linear_velocity
            <= MAX_LINEAR_VELOCITY
        ):

            logger.error(
                "Invalid linear velocity: %s",
                linear_velocity
            )

            return False

        if not (
            -MAX_ANGULAR_VELOCITY
            <= angular_velocity
            <= MAX_ANGULAR_VELOCITY
        ):

            logger.error(
                "Invalid angular velocity: %s",
                angular_velocity
            )

            return False

        # ----------------------------------
        # ACCEPT MOVEMENT
        # ----------------------------------

        self.velocity = {
            "linear": linear_velocity,
            "angular": angular_velocity
        }

        self.moving = (
            linear_velocity != 0.0
            or angular_velocity != 0.0
        )

        logger.info(
            "Simulated movement | Linear: %s | Angular: %s",
            linear_velocity,
            angular_velocity
        )

        return True

        
        
    # ======================================
    # STOP
    # ======================================

    def stop(self) -> bool:

        self.velocity = {
            "linear": 0.0,
            "angular": 0.0
        }

        self.moving = False

        logger.info("Simulated robot stopped.")

        return True

    # ======================================
    # SPEECH
    # ======================================

    def speak(self, text: str) -> bool:

        if not self.connected:

            logger.warning(
                "Speech rejected. Simulation is disconnected."
            )

            return False

        # Keep state diagnostics free of conversation content.
        self.current_speech = "OUTPUT_REQUESTED"

        logger.info(
            "Simulated Misty speech requested. Characters: %s",
            len(text)
        )

        print("\n[AISTY SIMULATION] Speech output requested.")

        return True

    # ======================================
    # LED
    # ======================================

    def set_led(
        self,
        red: int,
        green: int,
        blue: int
    ) -> bool:

        if not self.connected:

            logger.warning(
                "LED command rejected. Simulation is disconnected."
            )

            return False

        # Validate RGB values
        if not all(
            0 <= value <= 255
            for value in (red, green, blue)
        ):

            logger.error(
                "Invalid RGB values: (%s, %s, %s)",
                red,
                green,
                blue
            )

            return False

        self.led_color = {
            "red": red,
            "green": green,
            "blue": blue
        }

        logger.info(
            "Simulated LED color | RGB: (%s, %s, %s)",
            red,
            green,
            blue
        )

        return True

    def set_voice(self, speech_rate: float, pitch: float, volume: int) -> bool:
        """Record simulated voice settings (validated by SpeechOutputService)."""
        if not self.connected:
            return False
        self.voice = {"speech_rate": float(speech_rate), "pitch": float(pitch), "volume": int(volume)}
        logger.info("Simulated voice settings updated.")
        return True

    def stop_speaking(self) -> bool:
        """Stop simulated speech playback."""
        if not self.connected:
            return False
        self.current_speech = "STOPPED"
        logger.info("Simulated speech playback stopped.")
        return True

    def set_led_pattern(self, rgb, rgb2, pattern: str, period_ms: int) -> bool:
        if not self.connected or pattern not in ("BREATHE", "BLINK"):
            return False
        self.led_color = {"red": int(rgb[0]), "green": int(rgb[1]), "blue": int(rgb[2])}
        self.led_pattern = pattern
        return True

    def get_clearance(self, direction: str):
        return self.clearance.get(direction) if self.connected else None

    def move_head(self, pitch: float, roll: float, yaw: float) -> bool:
        if not self.connected:
            return False
        self.head = self.clamp_head(pitch, roll, yaw)
        return True

    def move_arms(self, left: float, right: float) -> bool:
        if not self.connected:
            return False
        self.arms = {"left": self.clamp_arm(left), "right": self.clamp_arm(right)}
        return True

    def set_expression(self, expression: str) -> bool:
        """Track an allowlisted expression without rendering user-provided text."""
        if not self.connected or not isinstance(expression, str):
            return False
        expression = expression.strip().upper()
        if expression not in self.EXPRESSIONS:
            return False
        self.expression = expression
        logger.info("Simulated expression changed: %s", expression)
        return True

    def play_action(self, name: str) -> bool:
        """Jump to the pose and face the built-in action ends with."""
        if not self.connected or name not in ACTIONS:
            return False
        _, _, _, expression, arms, head = ACTIONS[name]
        self.expression = expression or self.expression
        if arms:
            self.arms = {"left": self.clamp_arm(arms[0]), "right": self.clamp_arm(arms[1])}
        if head:
            self.head = self.clamp_head(*head)
        self.last_action = name
        return True

    def show_image(self, name: str) -> bool:
        if not self.connected or name not in IMAGES:
            return False
        self.expression = IMAGES[name][2] or self.expression
        return True

    def play_sound(self, name: str) -> bool:
        if not self.connected or name not in SOUNDS:
            return False
        self.last_sound = name
        return True

    # ======================================
    # STATUS
    # ======================================

    def get_status(self) -> dict:

        status = {
            "robot": "Misty 2",
            "mode": "SIMULATION",
            "connected": self.connected,
            "moving": self.moving,
            "velocity": self.velocity.copy(),
            "led_color": self.led_color.copy(),
            "expression": self.expression,
            "current_speech": self.current_speech,
            "voice": dict(self.voice),
            "head": dict(self.head),
            "arms": dict(self.arms)
        }

        logger.info(
            "Simulation status requested."
        )

        return status
