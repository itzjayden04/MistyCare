# Safety event triage

`GET /api/v1/safety/events/{event_id}/triage` returns a deterministic review-priority recommendation based on the recorded severity and existing human review outcome. The dashboard exposes the same result with a **Triage** action. A recorded `FALSE_POSITIVE` review receives `NO_FURTHER_REVIEW`; other events remain in an appropriate human-review queue.

The triage output is not a detector, verification result, threat classification, emergency decision, or notification. Confidence is never treated as verification, simulated inputs are identified, and `external_alert_sent` and `emergency_confirmed` remain false. External alert delivery and sensor-backed verification are not configured.
