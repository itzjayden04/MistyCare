# Local backend API

The API exposes companion chat/session management, reminders, safety event review and overall system status. It is intended for local development only.

## Start

1. Create the token once with `python scripts/create_api_token.py`, which adds a strong `BACKEND_API_TOKEN` to `.env` and shows it once. Add `--viewer` to also create a read-only `BACKEND_VIEWER_TOKEN`. Existing values are never overwritten. Do not commit or share the values.
2. Run `python -m backend.api` from the project root.
3. The server binds to `127.0.0.1:8000`; `GET /health` is a minimal unauthenticated liveness check. Every `/api/v1` route requires `Authorization: Bearer <token>`.
4. Open `http://127.0.0.1:8000/dashboard` for the system health, reminder and safety review dashboard. Its token field is cleared after connection and the token is not written to browser storage.

The runtime starts in the configured robot mode and currently accepts only `SIMULATION`. Do not bind this API to a public or LAN interface. No CORS origins are enabled. DeepSeek chat is disabled when provider initialization fails; reminder and safety services can remain available.

## Security (roadmap 9.7)

- **Admin token** (`BACKEND_API_TOKEN`) has full access. The optional **viewer token** (`BACKEND_VIEWER_TOKEN`) can only make GET requests, and gets 403 on changes and admin-only routes.
- After 10 failed logins within 5 minutes, that client is locked out for 5 minutes (HTTP 429).
- Every `/api` call is audited as metadata only: time, role, method, route template, status and duration. Admins can read it at `GET /api/v1/system/api-audit`.
- Responses carry `nosniff`, `DENY` framing, `no-referrer` and `no-store` headers.

## Routes

- `GET /api/v1/system/modules`; `POST /api/v1/system/modules/{reminder_scheduler|proactive_scheduler|ambient_presence}` with `{"action": "start"|"stop"}` (admin)
- `GET /api/v1/settings` (all user settings at once); `GET /api/v1/system/security` (admin)
- `POST /api/v1/voice/chat`, `GET/PUT /api/v1/voice/settings`, `POST /api/v1/voice/stop`
- `POST /api/v1/reading/continue`; `GET/PUT /api/v1/companion/ambient`
- `GET/PUT /api/v1/reminders/escalation`; `GET /api/v1/reminders/adherence?days=30`
- `POST /api/v1/safety/detections`; `POST /api/v1/safety/detect/smoke-alarm`; `POST /api/v1/safety/detect/fall`; `GET /api/v1/safety/detections/status`

- `GET /api/v1/status`
- `POST /api/v1/chat`
- `POST /api/v1/sessions`, `GET /api/v1/sessions/{id}`, `POST /api/v1/sessions/{id}/end`
- `GET/POST /api/v1/reminders`; `GET/PATCH/DELETE /api/v1/reminders/{id}`
- `GET /api/v1/reminders/{id}/events`; `POST /api/v1/reminders/{id}/acknowledge`, `/snooze` and `/cancel`
- `GET/POST /api/v1/safety/events`; `GET/DELETE /api/v1/safety/events/{id}`
- `GET /api/v1/safety/events/{id}/audit`; `POST .../{id}/review`, `/acknowledge` and `/close`
- `GET /api/v1/reports`; `POST /api/v1/reports/monthly/generate`; `GET /api/v1/reports/{year}/{month}?format=json|csv`

The safety event API records unverified observations and human review. It does not call contacts or emergency services. Presence-required reminders remain deferred until a real presence provider is configured.
