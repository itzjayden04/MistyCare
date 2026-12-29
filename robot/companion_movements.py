"""Bounded, predefined robot movements for companion activities."""

from threading import Event, Lock, Thread

from monitoring.logger import setup_logger


class CompanionMovementService:
    """Run short allowlisted choreographies on the connected simulator only."""

    ROUTINES = {
        "GENTLE_SWAY": (
            (0.0, 0.22, 0.8, (20, 150, 190), "HAPPY"),
            (0.0, -0.22, 0.8, (90, 90, 220), "CURIOUS"),
            (0.0, 0.18, 0.8, (20, 150, 190), "HAPPY"),
            (0.0, 0.0, 0.2, (0, 0, 0), "NEUTRAL"),
        ),
        "CELEBRATION": (
            (0.0, 0.35, 0.45, (255, 120, 20), "LOVE"),
            (0.0, -0.35, 0.45, (30, 160, 255), "HAPPY"),
            (0.0, 0.35, 0.45, (255, 120, 20), "LOVE"),
            (0.0, -0.35, 0.45, (30, 160, 255), "HAPPY"),
            (0.0, 0.0, 0.2, (0, 0, 0), "NEUTRAL"),
        ),
    }

    MAX_DURATION_SECONDS = 5.0

    def __init__(self, robot, mode="SIMULATION"):
        self.logger = setup_logger("AIstyCARE.CompanionMovements")
        self.robot = robot
        self.mode = str(mode).upper()
        self._lock = Lock()
        self._cancel = None
        self._thread = None
        self._state = {
            "running": False,
            "routine": None,
            "step": 0,
            "status": "IDLE",
        }

    def start(self, routine):
        if not isinstance(routine, str):
            return {"success": False, "error": "Routine must be an available name."}
        routine = routine.strip().upper()
        steps = self.ROUTINES.get(routine)
        if steps is None:
            return {"success": False, "error": "Routine is not available."}
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Movement routines are restricted to simulation mode."}
        status = self.robot.get_status() if self.robot is not None else {}
        if status.get("mode") != "SIMULATION" or not status.get("connected"):
            return {"success": False, "error": "Connected robot simulation is required."}
        with self._lock:
            if self._state["running"]:
                return {"success": False, "error": "A movement routine is already running."}
            cancel = Event()
            thread = Thread(
                target=self._run,
                args=(routine, steps, cancel),
                name="MistyCareMovementRoutine",
                daemon=True,
            )
            self._cancel = cancel
            self._thread = thread
            self._state = {"running": True, "routine": routine, "step": 0, "status": "RUNNING"}
            thread.start()
        return {"success": True, "routine": routine, "status": "RUNNING"}

    def stop(self):
        with self._lock:
            thread = self._thread
            cancel = self._cancel
            if not self._state["running"]:
                return {"success": True, "status": self._state["status"], "stopped": False}
            if cancel is not None:
                cancel.set()
        if thread is not None:
            thread.join(timeout=2.0)
            if thread.is_alive():
                return {
                    "success": False,
                    "status": "STOPPING",
                    "stopped": False,
                    "error": "Movement routine has not stopped yet.",
                }
        with self._lock:
            if self._state["running"]:
                self._state["running"] = False
                self._state["status"] = "STOPPED"
                self._state["step"] = 0
        return {"success": True, "status": self._state["status"], "stopped": True}

    def _run(self, routine, steps, cancel):
        status = "COMPLETED"
        try:
            elapsed = 0.0
            for index, (linear, angular, duration, color, expression) in enumerate(steps, start=1):
                if cancel.is_set():
                    status = "STOPPED"
                    break
                elapsed += duration
                if elapsed > self.MAX_DURATION_SECONDS:
                    status = "REJECTED"
                    break
                if not self.robot.set_expression(expression):
                    status = "FAILED"
                    break
                if not self.robot.set_led(*color):
                    status = "FAILED"
                    break
                if not self.robot.move(linear, angular):
                    status = "FAILED"
                    break
                with self._lock:
                    self._state["step"] = index
                if cancel.wait(duration):
                    status = "STOPPED"
                    break
        except Exception:
            status = "FAILED"
            self.logger.error("Movement routine failed. Routine: %s.", routine)
        finally:
            self._safe_stop()
            with self._lock:
                self._state.update({"running": False, "routine": routine, "status": status})
                self._cancel = None
                self._thread = None
            self.logger.info("Movement routine ended. Routine: %s; status: %s.", routine, status)

    def _safe_stop(self):
        if self.robot is None:
            return
        for action in (
            self.robot.stop,
            lambda: self.robot.set_led(0, 0, 0),
            lambda: self.robot.set_expression("NEUTRAL"),
        ):
            try:
                action()
            except Exception:
                self.logger.error("Movement safe-stop encountered an error.")

    def get_status(self):
        with self._lock:
            result = dict(self._state)
        result.update({"module": "CompanionMovementService", "mode": self.mode})
        return result

    def shutdown(self):
        result = self.stop()
        return {"success": result["success"], "status": "SHUTDOWN"}
