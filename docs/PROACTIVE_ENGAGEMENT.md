# Proactive check-ins

Proactive check-ins are **disabled by default**. When enabled, the local scheduler can dispatch one fixed, gentle prompt through the current robot speech interface. It does not call DeepSeek and does not invent emotional or safety observations.

A check-in is eligible only when all of these conditions hold:

- The user enabled the feature and the current PC local time is inside the configured window.
- The minimum interval has elapsed since the previous attempt and since the latest user conversation message.
- The daily attempt limit has not been reached.
- Quiet hours are inactive.
- Presence was explicitly set to temporary simulated-present through the development control; sensor detection is unavailable.
- MistyCare is running in simulation mode.

Attempts are recorded with type, timestamp and dispatch status. The event table does not store the prompt text, conversation content or inferred mood. `CLAIMED` attempts count toward the rate limits so a restart or dispatch failure cannot cause repeated prompts.

Configure the feature in the dashboard or through authenticated `GET`/`PUT /api/v1/settings/proactive-engagement`. Intervals are limited to 60–1440 minutes, and the daily cap is limited to 1–6 attempts. The current policy uses the Windows PC's local timezone.
