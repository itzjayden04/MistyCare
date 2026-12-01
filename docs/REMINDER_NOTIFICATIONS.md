# Reminder visual notifications

When reminder speech is accepted by the configured robot interface, `ReminderNotificationService` applies an allowlisted LED color based on numeric priority and a fixed `CURIOUS` expression. The highest-priority active reminder controls the display; active notices are restored when another one is acknowledged, snoozed, cancelled, or deleted. With no active visual notices, it requests the neutral expression and LED-off state.

The service is wired in simulation mode and does not change reminder delivery success if a visual channel fails. It stores only generic event metadata such as `VISUAL_NOTICE_DISPATCHED`, `VISUAL_NOTICE_FAILED`, and `VISUAL_NOTICE_CLEARED`; it never stores reminder text in those events. LED/expression support from a real Misty 2 has not been implemented or validated. Configurable escalation policies remain outstanding.
