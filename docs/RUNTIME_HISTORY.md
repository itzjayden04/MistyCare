# Runtime history and uptime reporting

After the database initializes, AIstyCARE records each application runtime session with a random run identifier, UTC start time, and either a clean stop timestamp or an `INTERRUPTED` status detected at the next startup. The authenticated status response reports whether the current process is recording its interval.

Monthly reports include `runtime_uptime.known_uptime_seconds`, completed and currently running session counts, and interrupted sessions with unknown end times. Runtime is clipped to the requested report period. Interrupted sessions contribute no guessed uptime because the application cannot know when the process stopped after a crash or power loss. The report marks runtime data incomplete when any such interval overlaps the report period.

Database backup creation and read-only integrity-verification attempts are recorded as maintenance events with action, outcome and timestamp. The authenticated `GET /api/v1/system/maintenance-events` route and dashboard show recent events, and monthly reports provide aggregate counts. History retains up to 5,000 records. No backup paths, database contents, or exception messages are stored in these events. Other maintenance actions are not tracked yet. Runtime session records contain no user or conversation information.
