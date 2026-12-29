# Offline speech input

AIstyCARE accepts caller-provided WAV audio through the authenticated local API. Audio must be uncompressed mono PCM16, 8–48 kHz, no more than 120 seconds and 4 MB. The service analyzes the bytes in memory and does not save them. It does not open the PC microphone.

## Optional decoder setup

The application uses Python 3.13 on Windows. Install the optional decoder into the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-speech.txt
```

Download a Vosk-compatible offline model for the desired language from the [Vosk model catalog](https://alphacephei.com/vosk/models), extract it locally, and set `SPEECH_MODEL_PATH` in the local `.env` to the extracted model directory. Restart AIstyCARE after changing the environment setting. The `.env` file is private and must not be committed.

The decoder is the established offline `vosk` package (pinned in `requirements-speech.txt`; it replaced an unverified `utterpy` pin on 2026-12-01). It is optional so the rest of AIstyCARE still starts without it, and speech recognition then shows as unavailable. Validate recognition accuracy for your chosen language before relying on it. A small English model (for example `vosk-model-small-en-us-0.15`) is a good starting point on a laptop.

Transcripts whose average word confidence is below 0.5 are reported as `LOW_CONFIDENCE`. The voice pipeline then asks the user to repeat instead of sending uncertain text to the AI.

## API

- `POST /api/v1/voice/transcribe` accepts JSON with `audio_wav_base64` and returns the recognized text, confidence when word scores are available, and recognition status.
- `POST /api/v1/voice/chat` transcribes the supplied audio, then passes non-empty recognized text to the existing companion conversation service. DeepSeek is used only if configured. `speak_response` is optional and speaks through the current robot interface, which remains simulation-only.

The `/voice/chat` route sends the recognized transcript through the normal conversation path, which may persist it and send it to DeepSeek under that service's existing behavior. Use `/voice/transcribe` when the transcript should not continue to chat. Neither route stores the input audio. These endpoints require the local bearer token and should only be used on the loopback API.
