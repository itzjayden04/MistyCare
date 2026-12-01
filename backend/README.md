# Local backend API

The API exposes companion chat/session management, reminders, safety event review and overall system status. It is intended for local development only.

## Start

1. Configure a strong `BACKEND_API_TOKEN` of at least 32 characters in the process environment or the local `.env` file. Do not commit or print the value.
2. Run `python -m backend.api` from the project root.
3. The server binds to `127.0.0.1:8000`; `GET /health` is a minimal unauthenticated liveness check. Every `/api/v1` route requires `Authorization: Bearer <token>`.
4. Open `http://127.0.0.1:8000/dashboard` for the system health, reminder and safety review dashboard. Its token field is cleared after connection and the token is not written to browser storage.

The runtime starts in the configured robot mode and currently accepts only `SIMULATION`. Do not bind this API to a public or LAN interface. No CORS origins are enabled. DeepSeek chat is disabled when provider initialization fails; reminder and safety services can remain available.

## Routes

- `GET /api/v1/status`
- `POST /api/v1/chat`
- `POST /api/v1/sessions`, `GET /api/v1/sessions/{id}`, `POST /api/v1/sessions/{id}/end`
- `GET/POST /api/v1/reminders`; `GET/PATCH/DELETE /api/v1/reminders/{id}`
- `GET /api/v1/reminders/{id}/events`; `POST /api/v1/reminders/{id}/acknowledge`, `/snooze` and `/cancel`
- `GET/POST /api/v1/safety/events`; `GET/DELETE /api/v1/safety/events/{id}`
- `GET /api/v1/safety/events/{id}/audit`; `POST .../{id}/review`, `/acknowledge` and `/close`
- `GET /api/v1/reports`; `POST /api/v1/reports/monthly/generate`; `GET /api/v1/reports/{year}/{month}?format=json|csv`

The safety event API records unverified observations and human review. It does not call contacts or emergency services. Presence-required reminders remain deferred until a real presence provider is configured.
