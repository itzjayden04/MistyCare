"""Simulation-only patrol plan configuration and safe control state."""

import re
from threading import RLock

from database.patrol_repository import PatrolRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class PatrolService:
    """Manage patrol metadata without claiming to move or sense the robot."""

    ROUTINES = {"ZONE_CHECK", "ROUTE_WALK"}
    DAYS = set(range(7))
    _TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    def __init__(self, repository=None, mode="SIMULATION"):
        self.logger = setup_logger("MistyCare.Patrol")
        self.repository = repository or PatrolRepository()
        self.mode = str(mode).strip().upper()
        self._lock = RLock()
        self._active = False
        self._last_interruption = None

    def get_configuration(self):
        try:
            configuration = self.repository.get()
            checks = self._safety_checks(configuration)
            return {"success": True, "configuration": configuration, "safety_checks": checks}
        except Exception:
            handle_error("PatrolService", RuntimeError("Patrol configuration could not be loaded."))
            return {"success": False, "error": "Patrol configuration is unavailable."}

    def update_configuration(self, zones, schedule):
        try:
            normalized_zones = self._validate_zones(zones)
            normalized_schedule = self._validate_schedule(schedule, normalized_zones)
            saved = self.repository.save(normalized_zones, normalized_schedule)
            with self._lock:
                self._active = False
                self._last_interruption = "CONFIGURATION_UPDATED"
            return {"success": True, "configuration": saved, "safety_checks": self._safety_checks(saved)}
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception:
            handle_error("PatrolService", RuntimeError("Patrol configuration could not be saved."))
            return {"success": False, "error": "Patrol configuration could not be saved."}

    def start(self):
        if self.mode != "SIMULATION":
            return {"success": False, "error": "Patrol control is restricted to simulation mode."}
        try:
            configuration = self.repository.get()
            checks = self._safety_checks(configuration)
            if not checks["ready"]:
                return {"success": False, "error": "Patrol safety checks failed.", "safety_checks": checks}
            with self._lock:
                if self._active:
                    return {"success": False, "error": "A simulated patrol plan is already active."}
                self._active = True
                self._last_interruption = None
            self.logger.info("Simulation patrol plan started; no robot movement or sensor checks were performed.")
            return {"success": True, **self.get_status(), "safety_checks": checks}
        except Exception:
            handle_error("PatrolService", RuntimeError("Patrol plan could not be started."))
            return {"success": False, "error": "Patrol plan could not be started."}

    def stop(self, reason="USER_REQUEST"):
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 100:
            return {"success": False, "error": "Interruption reason must be 1–100 characters."}
        with self._lock:
            was_active = self._active
            self._active = False
            self._last_interruption = reason.strip() if was_active else self._last_interruption
        return {"success": True, **self.get_status(), "interrupted": was_active}

    def get_status(self):
        with self._lock:
            return {
                "module": "PatrolService",
                "mode": self.mode,
                "active": self._active,
                "state": "SIMULATED_PLAN_ACTIVE" if self._active else "IDLE",
                "last_interruption": self._last_interruption,
                "movement_performed": False,
                "sensor_checks_performed": False,
                "sensor_detection_available": False,
            }

    @classmethod
    def _validate_zones(cls, zones):
        if not isinstance(zones, list) or len(zones) > 50:
            raise ValueError("zones must be a list containing at most 50 entries.")
        result, identifiers = [], set()
        for zone in zones:
            if not isinstance(zone, dict) or set(zone) - {"id", "label", "enabled"}:
                raise ValueError("Each zone must contain only id, label, and enabled.")
            identifier, label, enabled = zone.get("id"), zone.get("label"), zone.get("enabled", True)
            if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", identifier):
                raise ValueError("Zone IDs must be 1–40 letters, digits, underscores, or hyphens.")
            if identifier in identifiers:
                raise ValueError("Zone IDs must be unique.")
            if not isinstance(label, str) or not label.strip() or len(label.strip()) > 100:
                raise ValueError("Zone labels must contain 1–100 characters.")
            if not isinstance(enabled, bool):
                raise ValueError("Zone enabled must be a boolean.")
            identifiers.add(identifier)
            result.append({"id": identifier, "label": label.strip(), "enabled": enabled})
        return result

    @classmethod
    def _validate_schedule(cls, schedule, zones):
        if not isinstance(schedule, list) or len(schedule) > 100:
            raise ValueError("schedule must be a list containing at most 100 entries.")
        zone_map = {zone["id"]: zone for zone in zones}
        result = []
        for entry in schedule:
            if not isinstance(entry, dict) or set(entry) - {"id", "days", "start_local", "routine", "zone_ids", "enabled"}:
                raise ValueError("Schedule entries contain unsupported fields.")
            identifier, days = entry.get("id"), entry.get("days")
            start_local, routine = entry.get("start_local"), entry.get("routine")
            zone_ids, enabled = entry.get("zone_ids"), entry.get("enabled", True)
            if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", identifier):
                raise ValueError("Schedule IDs must be 1–40 letters, digits, underscores, or hyphens.")
            if not isinstance(days, list) or not days or any(type(day) is not int or day not in cls.DAYS for day in days):
                raise ValueError("Schedule days must be a non-empty list of weekday numbers from 0 to 6.")
            if not isinstance(start_local, str) or not cls._TIME.fullmatch(start_local):
                raise ValueError("start_local must use 24-hour HH:MM format.")
            if not isinstance(routine, str) or routine not in cls.ROUTINES:
                raise ValueError("Unsupported patrol routine.")
            if (not isinstance(zone_ids, list) or not zone_ids
                    or any(not isinstance(z, str) or z not in zone_map or not zone_map[z]["enabled"] for z in zone_ids)):
                raise ValueError("Each schedule must reference enabled, configured zones.")
            if len(set(zone_ids)) != len(zone_ids):
                raise ValueError("A schedule cannot repeat a zone ID.")
            if not isinstance(enabled, bool):
                raise ValueError("Schedule enabled must be a boolean.")
            result.append({"id": identifier, "days": sorted(set(days)), "start_local": start_local,
                           "routine": routine, "zone_ids": zone_ids, "enabled": enabled})
        if len({entry["id"] for entry in result}) != len(result):
            raise ValueError("Schedule IDs must be unique.")
        return result

    @classmethod
    def _safety_checks(cls, configuration):
        zones = configuration.get("zones", [])
        schedule = configuration.get("schedule", [])
        active_zones = [z for z in zones if z.get("enabled") is True]
        active_entries = [s for s in schedule if s.get("enabled") is True]
        valid_routes = all(
            s.get("routine") in cls.ROUTINES
            and bool(s.get("zone_ids"))
            and all(zone_id in {z["id"] for z in active_zones} for zone_id in s["zone_ids"])
            for s in active_entries
        )
        configured = bool(active_zones and active_entries)
        return {
            "ready": configured and valid_routes,
            "configured_zones": len(active_zones),
            "enabled_schedules": len(active_entries),
            "routes_reference_enabled_zones": valid_routes,
            "movement_controller_available": False,
            "sensors_available": False,
        }
