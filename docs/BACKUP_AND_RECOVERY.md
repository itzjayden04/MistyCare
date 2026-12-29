# Database backup and recovery

AIstyCARE can create an online SQLite backup while the application is running. The authenticated local API writes integrity-checked snapshots under `data/backups/` in the project directory. The service creates a unique filename, verifies the snapshot with SQLite `PRAGMA integrity_check`, and returns only its filename, size, timestamp, and integrity result. It does not expose database rows, accept caller-supplied paths, overwrite existing files, or delete old backups.

## Create and list backups

Use the local API with the configured bearer token:

- `POST /api/v1/system/backups` creates a snapshot.
- `GET /api/v1/system/backups?limit=50` lists up to 100 recent snapshots.
- `POST /api/v1/system/backups/{filename}/verify` opens a listed snapshot read-only and returns its SQLite integrity result.

Run the API on loopback as documented in the project setup. Protect the project directory and backup files with the same access controls as the database: backups contain the same personal data as the live database. Copy selected backups to a separately secured storage location as part of the operator's maintenance procedure; this application does not perform off-device copies or retention cleanup.

## Manual recovery

1. Stop AIstyCARE and confirm its Python process has exited so no database connections remain open.
2. Preserve the current `data/mistycare.db` by moving or copying it to a separately named incident file. Do not overwrite it.
3. Select a known-good file from `data/backups/` and verify its integrity with the authenticated read-only API, or if SQLite is installed run `sqlite3 <backup-file> "PRAGMA integrity_check;"`; the expected output is `ok`.
4. Copy the selected file to `data/mistycare.db`, preserving the original backup.
5. Start AIstyCARE in simulation mode and inspect startup and database diagnostics before resuming use.
6. If initialization fails or data is inconsistent, stop the application and restore the preserved incident file. Keep both files for investigation.

Recovery is a manual operator procedure. There is no API endpoint that replaces or restores the live database. Backups created before schema changes may require the application's supported database initialization or a future migration procedure; retain a separate copy before attempting recovery.
