# User-reported emotional adaptation

`POST /api/v1/chat` accepts an optional `self_reported_cue` value: `UPSET`, `ANXIOUS`, `LONELY`, `LOW_ENERGY`, or `OKAY`. The cue is explicitly supplied by the caller for that turn. The service maps it through a fixed allowlist into system-prompt guidance; arbitrary caller text is never added as emotional guidance.

The cue is request-scoped and is not saved as a separate profile, memory, or event. Normal chat persistence still stores the user's message and the assistant's reply. Omit the field to use the ordinary conversation path. This feature does not analyze text/audio/video for emotion, infer diagnoses, establish an emergency, or replace professional or human support.

Example request body:

```json
{
  "message": "Can you stay with me while I settle down?",
  "self_reported_cue": "ANXIOUS",
  "speak_response": false
}
```

This implementation is simulation compatible and does not issue robot commands unless the normal optional speech output path is requested. Manual API/provider behavior verification remains outstanding.
