# Persistent diagnostics

The local diagnostics endpoint and dashboard expose module status and error-type metadata. Once the database initializes, events are written to SQLite and survive application restarts. Events recorded before database initialization are replayed when persistence becomes available.

The stored fields are timestamp, event kind, normalized module name, allowlisted status, and exception type. Exception messages, stack traces, provider response bodies, and user content are excluded. Storage is capped at the 5,000 newest records; pruning occurs in the same transaction as each insertion. If persistence is unavailable, the bounded in-memory diagnostic store continues to operate and the API returns 503 for persistent history rather than claiming a durable result.

The authenticated `GET /api/v1/diagnostics/events` route accepts `limit` (1–500), `module`, and `kind` filters. Use the dashboard filters for the same view. Diagnostics are operational metadata and should still be protected with the local database and API token.
