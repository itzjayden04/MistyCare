# Human-gated simulated escalation

`POST /api/v1/safety/events/{event_id}/escalations` queues an escalation only after a human has set the safety event review outcome to `CONFIRMED`. Priority is user-selected from 1 (highest) to 5 (lowest). A unique escalation record is persisted per safety event, and each transition is written to the safety event audit history.

The queue supports up to three operator-recorded simulated attempts. Outcomes are `SIMULATED_DELIVERED`, `SIMULATED_FAILED`, and `SIMULATED_NO_RESPONSE`; failures and no-response outcomes remain retryable until the maximum is reached. A simulated-delivered record can be acknowledged by an operator. Revising the safety review to a non-confirmed outcome cancels an unacknowledged escalation in the same transaction.

The dashboard exposes queue, attempt, and acknowledgement controls. These are state-machine exercises only: AIstyCARE has no contact registry in this module, sends no message, makes no phone call, and must not be treated as an emergency notification service. All results report `external_contact_attempted: false`.
