# Simulated emergency contact workflow

For a persisted escalation, `POST /api/v1/safety/escalations/{escalation_id}/contact-attempts` records an operator-selected symbolic slot (`PRIMARY_CONTACT`, `SECONDARY_CONTACT`, or `CARE_TEAM`), channel (`CALL` or `TEXT`), and outcome (`CONNECTED`, `NO_ANSWER`, or `FAILED`). Attempts share the escalation's three-attempt cap, update its retry/failure/delivered state, and append a metadata-only safety audit entry. `GET .../contact-attempts` returns that attempt history.

The symbolic slots contain no phone numbers, names, or endpoints. Outcomes are explicitly simulated and do not invoke telephony, SMS, or another external service. Real emergency contact storage and calling require a separately secured, hardware/service-integrated implementation. The existing human-confirmed event gate remains mandatory; AI detections alone cannot start the workflow.
