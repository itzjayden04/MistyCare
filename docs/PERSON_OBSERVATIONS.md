# Familiarity and person observation in simulation

The authenticated familiarity API stores only a user-chosen alias and an explicit consent confirmation. It does not store face images, embeddings, biometrics, or inferred identity. Entries can be listed and deleted:

- `GET /api/v1/safety/familiar-people`
- `POST /api/v1/safety/familiar-people` with `{"alias":"Caregiver A","consent_confirmed":true}`
- `DELETE /api/v1/safety/familiar-people/{person_id}`

Read, save, and delete actions create metadata-only profile audit events. The explicit simulation observation route is `POST /api/v1/safety/person-observations`, with an optional registered alias, confidence value, and severity. It records a normal `NEEDS_REVIEW` safety event with source `SIMULATED_USER_INPUT`; an omitted alias is classified as unregistered. Caller-provided confidence is not detector confidence, and the classification does not establish a threat or emergency.

Automated person detection, tracking, camera input, recognition, and alerting are unavailable. Do not use simulated observations as evidence of actual presence or identity.
