"""Create and list integrity-checked SQLite online backups in project data."""

import os
import re
import sqlite3
from contextlib import closing
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from config import Config
from database.maintenance_event_repository import MaintenanceEventRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class DatabaseBackupService:
    """Make bounded, non-overwriting backups without exposing database contents."""

    PREFIX = "mistycare-"
    SUFFIX = ".sqlite3"
    MAX_LIST_SIZE = 100

    def __init__(self, database_path=None, backup_directory=None, maintenance_repository=None):
        self.logger = setup_logger("MistyCare.DatabaseBackup")
        self.database_path = Path(database_path or Config.DATABASE_PATH)
        self.project_root = Path(Config.BASE_DIR).resolve()
        self.backup_directory = Path(
            backup_directory or (self.project_root / "data" / "backups")
        )
        self.maintenance_repository = maintenance_repository or MaintenanceEventRepository()

    def create_backup(self):
        created_path = None
        try:
            if not self.database_path.is_file():
                self._record_maintenance("FAILED")
                return {"success": False, "error": "Database file is unavailable."}
            backup_dir = self._validated_backup_directory(create=True)
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            filename = f"{self.PREFIX}{timestamp}-{uuid.uuid4().hex[:10]}{self.SUFFIX}"
            destination = backup_dir / filename
            descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            created_path = destination

            with closing(sqlite3.connect(self._readonly_uri(self.database_path), uri=True)) as source:
                with closing(sqlite3.connect(destination)) as target:
                    source.backup(target)
                    integrity = target.execute("PRAGMA integrity_check").fetchone()
                    if not integrity or integrity[0] != "ok":
                        raise RuntimeError("SQLite backup integrity check failed.")

            backup_metadata = self._serialize(destination)
            maintenance_recorded = self._record_maintenance("COMPLETED")
            return {
                "success": True,
                "backup": backup_metadata,
                "integrity_check": "ok",
                "maintenance_recorded": maintenance_recorded,
            }
        except Exception:
            if created_path is not None:
                try:
                    created_path.unlink(missing_ok=True)
                except OSError:
                    self.logger.warning("A partial database backup could not be removed.")
            handle_error("DatabaseBackup", RuntimeError("Database backup could not be created."))
            self._record_maintenance("FAILED")
            return {"success": False, "error": "Database backup could not be created."}

    def _record_maintenance(self, outcome):
        return self._record_maintenance_action("DATABASE_BACKUP", outcome)

    def _record_maintenance_action(self, action, outcome):
        try:
            recorded = self.maintenance_repository.record(action, outcome)
            if not recorded:
                self.logger.warning("Backup maintenance metadata could not be recorded.")
            return recorded is True
        except Exception:
            self.logger.warning("Backup maintenance metadata could not be recorded.")
            return False

    def list_backups(self, limit=50):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= self.MAX_LIST_SIZE:
            return {"success": False, "error": "limit must be an integer from 1 to 100."}
        try:
            directory = self._validated_backup_directory(create=False)
            if not directory.exists():
                return {"success": True, "backups": []}
            files = sorted(
                (item for item in directory.iterdir() if not item.is_symlink() and item.is_file() and self._valid_filename(item.name)),
                key=lambda item: item.stat().st_mtime,
                reverse=True,
            )[:limit]
            return {"success": True, "backups": [self._serialize(item) for item in files]}
        except Exception:
            handle_error("DatabaseBackup", RuntimeError("Backup list could not be loaded."))
            return {"success": False, "error": "Backup list is unavailable.", "backups": []}

    def verify_backup(self, filename):
        """Read a known backup file and report SQLite integrity without restoring it."""
        if not self._valid_filename(filename):
            return {"success": False, "error": "Backup filename is invalid."}
        try:
            directory = self._validated_backup_directory(create=False)
            candidate = directory / filename
            if candidate.is_symlink() or not candidate.is_file():
                return {"success": False, "error": "Backup file was not found."}
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(directory.resolve(strict=True))
            database_uri = self._readonly_uri(resolved)
            try:
                with closing(sqlite3.connect(database_uri, uri=True)) as backup:
                    integrity = backup.execute("PRAGMA integrity_check").fetchone()
                valid = bool(integrity and integrity[0] == "ok")
            except sqlite3.Error:
                valid = False
            recorded = self._record_maintenance_action(
                "DATABASE_BACKUP_VERIFY",
                "COMPLETED" if valid else "FAILED",
            )
            return {
                "success": True,
                "filename": filename,
                "valid": valid,
                "integrity_check": "ok" if valid else "failed",
                "maintenance_recorded": recorded,
            }
        except Exception:
            handle_error("DatabaseBackup", RuntimeError("Backup verification could not be completed."))
            return {"success": False, "error": "Backup verification could not be completed."}

    def get_status(self):
        return {
            "module": "DatabaseBackupService",
            "available": True,
            "backup_directory": "data/backups",
            "automatic_retention_or_deletion": False,
            "restore_endpoint_available": False,
        }

    def _validated_backup_directory(self, create):
        # Validate the location BEFORE creating anything, so a misconfigured
        # path never creates folders outside the project.
        resolved = self.backup_directory.resolve(strict=False)
        try:
            resolved.relative_to(self.project_root)
        except ValueError as exc:
            raise ValueError("Backup directory must stay within the project directory.") from exc
        if create:
            resolved.mkdir(parents=True, exist_ok=True)
        return resolved.resolve(strict=create)

    @classmethod
    def _valid_filename(cls, filename):
        return (
            isinstance(filename, str)
            and Path(filename).name == filename
            and re.fullmatch(
                rf"{re.escape(cls.PREFIX)}\d{{8}}T\d{{6}}Z-[a-f0-9]{{10}}{re.escape(cls.SUFFIX)}",
                filename,
            ) is not None
        )

    @staticmethod
    def _readonly_uri(path):
        encoded_path = quote(Path(path).resolve().as_posix(), safe="/:")
        return f"file:{encoded_path}?mode=ro"

    @classmethod
    def _serialize(cls, path):
        stat = path.stat()
        return {
            "filename": path.name,
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        }
