# Night monitoring in simulation

Night monitoring has a persisted, opt-in local-time window and independent `alert_on_movement` / `alert_on_presence` review recommendation settings. Authenticated API and dashboard controls manage the window. The window supports both same-day and overnight ranges; equal start/end times are rejected while enabled.

`POST /api/v1/safety/night-monitoring/simulate-observation` accepts `MOVEMENT`, `PERSON_PRESENCE`, or `NO_ACTIVITY`, caller-supplied confidence, and an optional timezone-aware observation time. Movement and presence create ordinary `NEEDS_REVIEW` safety events with source `SIMULATED_USER_INPUT`; the returned `operator_attention_recommended` follows the saved policy. `NO_ACTIVITY` creates no event. Observation is rejected when monitoring is disabled or outside its configured window.

These controls do not access sensors, detect activity, or dispatch notifications. Review recommendations appear in the existing safety event dashboard. No emergency is inferred or confirmed.
