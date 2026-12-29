"""
AIstyCARE Robot Package

Provides the robot interface and simulation
implementation for AIstyCARE.
"""

from robot.robot_interface import RobotInterface
from robot.simulation import MistySimulation
from robot.companion_movements import CompanionMovementService
from robot.copycat_game import CopycatMovementGame


__all__ = [
    "RobotInterface",
    "MistySimulation",
    "CompanionMovementService",
    "CopycatMovementGame",
]
