# Offline speech input

MistyCare accepts caller-provided WAV audio through the authenticated local API. Audio must be uncompressed mono PCM16, 8–48 kHz, no more than 120 seconds and 4 MB. The service analyzes the bytes in memory and does not save them. It does not open the PC microphone.

## Optional decoder setup

The application uses Python 3.13 on Windows. Install the optional decoder into the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-speech.txt
```

Download a Vosk-compatible offline model for the desired language from the [Vosk model catalog](https://alphacephei.com/vosk/models), extract it locally, and set `SPEECH_MODEL_PATH` in the local `.env` to the extracted model directory. Restart MistyCare after changing the environment setting. The `.env` file is private and must not be committed.

The selected `utterpy` decoder is a recent pre-alpha project with Python 3.9+ Windows wheels; it is optional so the rest of MistyCare can still start if it is unavailable. It consumes Vosk-format models. Review its current project status and validate recognition accuracy for the selected language before relying on it. The system will show speech recognition as unavailable if the package or model cannot be loaded.

## API

- `POST /api/v1/voice/transcribe` accepts JSON with `audio_wav_base64` and returns the recognized text, confidence when word scores are available, and recognition status.
- `POST /api/v1/voice/chat` transcribes the supplied audio, then passes non-empty recognized text to the existing companion conversation service. DeepSeek is used only if configured. `speak_response` is optional and speaks through the current robot interface, which remains simulation-only.

The `/voice/chat` route sends the recognized transcript through the normal conversation path, which may persist it and send it to DeepSeek under that service's existing behavior. Use `/voice/transcribe` when the transcript should not continue to chat. Neither route stores the input audio. These endpoints require the local bearer token and should only be used on the loopback API.
