import os

# Every "python -m tests.<name>" imports this first: keep tests on the simulator.
# (tests/hardware_misty_manual.py talks to the real robot explicitly.)
os.environ["MISTYCARE_FORCE_SIMULATION"] = "1"
