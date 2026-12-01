# MistyCare

An AI-powered emotional companion and safety surveillance system built around an LLM-integrated social robot. The Windows PC runs the intelligence and backend: AI, memory, reminders, safety logic, API and dashboard. Misty 2 is the physical interaction platform. Development currently runs in **simulation mode**.

Development status lives in **[MISTYCARE_ROADMAP.md](MISTYCARE_ROADMAP.md)**, the single source of truth.

## 1. Set up (Windows, Python 3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optional extras:

```powershell
pip install -r requirements-speech.txt      # offline speech recognition (Vosk); see docs/SPEECH_SETUP.md
pip install -r requirements-reporting.txt   # PDF export of monthly reports (ReportLab)
```

## 2. Configure `.env`

`.env` is private and git-ignored. Never commit or share it.

| Key | Purpose |
| --- | --- |
| `ROBOT_MODE` | `SIMULATION` (the only supported mode until hardware work is authorized) |
| `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` | AI provider |
| `DATABASE_PATH` | SQLite file, default `data/mistycare.db` |
| `BACKEND_API_TOKEN` | Admin token for the local API and dashboard. Create it with the command below. |
| `BACKEND_VIEWER_TOKEN` | Optional read-only token (`--viewer`) |
| `SPEECH_MODEL_PATH` | Optional folder of a downloaded Vosk model |

```powershell
python scripts/create_api_token.py
```

This adds the token to `.env` and shows it once. Add `--viewer` to also create the read-only token. Existing values are never overwritten.

## 3. Run

```powershell
python -m backend.api
```

This starts MistyCare and the API on `127.0.0.1:8000` (loopback only). Open `http://127.0.0.1:8000/dashboard` and paste the token. The **Control centre** at the bottom has robot commands, AI diagnostics, module start/stop, settings and the API activity log.

Stop it with `Ctrl+C`. Every worker shuts down and the runtime interval is recorded.

### Talk to the real Misty

```powershell
python scripts/talk_to_misty.py
```

For hands-free use, run `python scripts/talk_to_misty.py --wake`, say "Hello Misty", wait for "Yes?", then ask when the light turns blue (`Ctrl+C` quits). In this mode Misty records short clips continuously; nothing heard before the wake phrase is shown, saved or sent.

Without `--wake`: press Enter, speak English while Misty's light is blue, and Misty answers aloud. Type `q` to quit. This is push-to-talk: Misty does not listen unless you press Enter. Audio is deleted after each turn; the conversation text is saved and sent to DeepSeek like any chat.

## 4. Test

```powershell
python -m tests.run_all_tests
```

This runs every offline test against a throw-away database, so your real data is never touched. `--live` also runs the tests that call DeepSeek and Gemini (a small token cost). To run one test on its own, set `DATABASE_PATH` to a scratch file first:

```powershell
$env:DATABASE_PATH = "$env:TEMP\mistycare_test.db"; python -m tests.test_reminders_manual
```

Tests that clear tables refuse to run against `data/mistycare.db`.

## 5. Maintain

- **Backups:** `POST /api/v1/system/backups` creates integrity-checked snapshots in `data/backups/`. Restoring is a manual, documented procedure: see [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md). Copy backups off the laptop yourself, because they contain personal data.
- **Health:** `/api/v1/status`, the dashboard's diagnostics panels, and `logs/mistycare.log` (metadata only).
- **Background workers** (reminders, proactive check-ins, ambient presence, data retention) can be stopped and started from the dashboard without a restart.
- **Data retention** runs once a day. Important data (saved memories in use, medication history, closed safety events) is kept 6 months; everyday data (chat history, switched-off memories, finished general reminders, diagnostics) is kept 1 month. Change it in `.env` with `RETENTION_IMPORTANT_DAYS`, `RETENTION_EVERYDAY_DAYS` or `RETENTION_ENABLED=false`.
- **Version control:** a local git repository with no remote. Commit after each verified roadmap section.

## Safety and privacy principles

- Every safety detection is **unverified** until a human reviews it. MistyCare never contacts emergency services or people by itself; the contact workflow is simulated.
- Camera-based detection is supplementary and never replaces a certified smoke or fire alarm.
- Medication tracking records only what the user reports. MistyCare never infers that a dose was taken.
- MistyCare does not diagnose health or emotional conditions. Reports contain counts, not conversation text.
- AI output is cleaned and validated before it is used or spoken.
