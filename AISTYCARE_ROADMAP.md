# AIstyCARE Development Roadmap

**Project:** AIstyCARE (called MistyCare until 2026-12-30): An AI-Powered Emotional Companion and Safety Surveillance System Using an LLM-Integrated Social Robot.

This file is the **single source of truth** for AIstyCARE development status. The Windows PC hosts the intelligence and backend (AI, memory, processing, orchestration, monitoring). Misty 2 is the physical interaction platform. Development stays in **simulation mode** until real-robot work is explicitly authorized.

Last audited: **2026-12-01**. Entries before 2026-12-30 keep the old names (MistyCare, Misty, "Hello Misty"); the robot is now **Aisty** and the wake phrase is **"Hello Aisty"**. The hardware is still a Misty II.

---

## Status legend

| Status | Meaning |
| --- | --- |
| ✅ **Completed & verified** | Implemented, and its dedicated manual test passes on the date shown. |
| 🔶 **In progress** | Currently being developed. |
| 🔷 **Implemented, unverified** | Code exists (mostly written by Codex out of order, before 2026-12-01) but has **no dedicated test and has not been reviewed**. It does not count as done. It gets verified when its turn comes in the development order. |
| ⬜ **Planned** | Not implemented yet. |
| 🤖 **Hardware-dependent** | Needs real Misty 2 hardware or extra sensors. Simulation code may exist, but real behaviour can't be verified here. |
| ⛔ **Blocked** | Waiting on a dependency or a decision (the reason is noted). |
| ✖ **Out of scope** | Deliberately excluded by the project owner. |

## Numbering reconciliation

Two numbering schemes are in use. Both refer to the same work:

| Master roadmap (this file) | Code / test comment numbering | Area |
| --- | --- | --- |
| 2.1 – 2.4 | Sections 4 – 7 | Core infrastructure |
| 2.5.1 – 2.5.14 | Sections 8.1 – 8.14 | Database and memory |
| 2.6 | Section 9.1 | DeepSeek AI client |
| 2.7.1 – 2.7.7 | Sections 9.2.1 – 9.2.7 | AI conversation engine (**2.7.N = 9.2.N**) |
| 3.x – 13.x | (no code numbering yet) | Functional branches |

Rule going forward: **new code, tests and docs cite the master number first**, with the code number in brackets where one exists, e.g. `2.7.4 [9.2.4] AI Response Processing`.

The previous Codex version of this file renumbered everything into "Phases" and reused 8.x for the Safety Sentinel, which collided with memory sections 8.1–8.14. That scheme is retired. The master development sequence (Phases 1–14) is kept below only as an ordering view.

## Verification log

| Date | What was run | Result |
| --- | --- | --- |
| 2026-12-01 | All 30 `tests/test_*_manual.py` against a scratch copy of the database (live-API tests for DeepSeek and Gemini skipped) | 27 pass. The 3 application start-up tests failed because of a Codex regression (`Config.BASE_DIR` missing, used by `database/backup_service.py`). Fixed in `config.py`; the bootstrap suite passes. |
| 2026-12-01 | New `test_response_processor_manual` (2.7.4) plus the full suite re-run | All 29 offline tests pass (DeepSeek and Gemini live tests skipped). |
| 2026-12-01 | New `test_conversation_persistence_manual` (2.7.5) and `test_error_recovery_manual` (2.7.6), plus the full suite re-run | All 34 offline tests pass. |
| 2026-12-01 | Live `test_conversation_integration_manual` (2.7.7) | Pass. Safety reply reviewed by hand. |
| 2026-12-01 | New `test_ai_intelligence_manual` (2.8) plus the full suite | All 35 offline tests pass. |
| 2026-12-01 | New `test_speech_voice_manual` (7.1–7.6) plus the full suite | All 36 offline tests pass. |
| 2026-12-01 | New `test_companion_manual` (4.1–4.10) plus the full suite | All 37 offline tests pass. |
| 2026-12-01 | New `test_reminders_manual` (5.1–5.7) plus the full suite | All 38 offline tests pass. |
| 2026-12-01 | New `test_safety_manual` (3.1–3.13) plus the full suite | All 39 offline tests pass. |
| 2026-12-01 | New `test_backend_api_manual` (9.1–9.7) plus the full suite | All 40 offline tests pass. |
| 2026-12-01 | New `test_dashboard_manual` (10.x) plus the full suite; dashboard checked by hand in a browser | All 41 offline tests pass. |
| 2026-12-01 | New `test_reports_manual` (6.1–6.7) plus the full suite | All 42 offline tests pass. |
| 2026-12-01 | New `test_system_scenarios_manual` (13.4–13.6) and `test_governance_manual` (12.x); `python -m tests.run_all_tests` | 44 passed, 0 failed, 3 live tests skipped. |
| 2026-12-01 | Installed vosk 0.3.45 and reportlab 4.5.1; added the standard retention policy and scheduler | 44 passed (the PDF export now renders in the test). |
| 2026-12-01 | `compileall` across the project; FastAPI `create_app()` / OpenAPI build (69 routes); unauthenticated request → 401 | Pass |
| 2026-12-08 | New `test_pet_behaviour_manual` (pet-like autonomy P1–P8) plus `python -m tests.run_all_tests` | 51 passed, 0 failed, 3 live tests skipped. |
| 2026-12-08 | Patrol mode, curves, speed, drive pad (M1–M5); full suite; Manual control page checked in a browser | 51 passed, 0 failed, 3 live tests skipped. |

How to run a test: `python -m tests.<test_name>` from the project root inside `.venv`. To avoid touching `data/mistycare.db`, set `DATABASE_PATH` to an absolute scratch path first.

---

## Current checkpoint

- **Software roadmap complete and verified (2026-12-01):** 2.x, 3.x, 4.x, 5.x, 6.x, 7.x, 9.x, 10.x, 12.x and 13.x (except 13.7). 44 offline tests pass, plus one live DeepSeek run.
- **Waiting on the owner:**
  - Run `python scripts/create_api_token.py` (the dashboard and API need it).
- **Current (🤖):** Phase 12 real Misty 2 integration (section 8): adapter running on hardware; owner to choose which simulation-only features to enable for real mode.
- **Out of scope:** Phase 14 / Branch 10 (Gen 2 hardware).
---

# 1. Overall system architecture

| Component | Primary responsibility |
| --- | --- |
| Windows PC | AI inference requests, memory, backend, processing, orchestration, monitoring and system logic |
| Misty 2 | Physical interaction, movement, facial expressions, speech output, sensor access and robot actions |
| DeepSeek | Natural-language conversation and AI-generated responses (active provider; Gemini is legacy only) |
| SQLite database | Conversations, memory, reminders, events, logs and report data |
| AI modules | Companion intelligence, detection, reasoning and contextual processing |
| Backend | Integration, API interfaces, module coordination and system management |

# 2. Branch 1: Core Infrastructure & AI Intelligence

| # | Item | Status | Evidence / notes |
| --- | --- | --- | --- |
| 2.1 [4] | Central configuration management | ✅ 2026-12-01 | `config.py`. `Config.BASE_DIR` added 2026-12-01 to fix the Codex start-up regression. |
| 2.2 [5] | Logging, error handling, health monitoring | ✅ 2026-12-01 | logger / error_handler / health_check / system_monitor / monitoring_package tests pass. Codex edited these files; the tests still pass. |
| 2.3 [6] | Robot abstraction & simulation | ✅ 2026-12-01 | robot_simulation / movement_safety / input_validation / robot_package tests pass. Codex edited these files; the tests still pass. |
| 2.4 [7] | System bootstrap & start-up orchestration | ✅ 2026-12-01 | bootstrap suite passes (after the fix). `main.py` now also starts Codex-added services; see 9.1. |
| 2.5 [8.1–8.14] | Persistent memory & database infrastructure | ✅ 2026-12-01 | All database_* and memory_* tests, plus conversation_context, context_validation and validated_context_pipeline, pass. |
| 2.6 [9.1] | DeepSeek AI provider integration | ✅ (owner-verified before Codex; offline re-check 2026-12-01) | Codex later edited `ai/deepseek_client.py` (multi-message input, retryable metadata, finish_reason/usage). These paths were re-verified offline by `test_error_recovery_manual`. The live `test_deepseek_client_manual` has not been re-run. |

## 2.7 AI Conversation Engine [9.2]

| # | Item | Status | Evidence / notes |
| --- | --- | --- | --- |
| 2.7.1 [9.2.1] | Conversation engine foundation | ✅ 2026-12-01 | `test_conversation_engine_foundation_manual` passes. |
| 2.7.2 [9.2.2] | System prompt & personality configuration | ✅ 2026-12-01 | `test_system_prompt_manual` passes. |
| 2.7.3 [9.2.3] | Context-to-AI request builder | ✅ 2026-12-01 | `test_request_builder_manual` passes. Codex later added communication-style, topic and self-reported-cue inputs, which are not covered by that test. |
| 2.7.4 [9.2.4] | AI response processing | ✅ 2026-12-01 | `ai/response_processor.py` + `tests/test_response_processor_manual.py` (14 checks, offline). It validates the result structure; removes control and invisible characters and leading speaker labels; rejects echoed memory-context or system-prompt text and provider `content_filter`; on `finish_reason=length` it drops the unfinished last sentence; it caps length at a sentence boundary; it builds a Markdown-free `speech_text` for robot speech; it allowlists model, finish-reason and usage metadata; it keeps statistics. The engine returns `speech_text`, `truncated`, `processing_notes` and a rejection `reason`, and persists only the cleaned reply. Companion and voice speech now use `speech_text`. |
| 2.7.5 [9.2.5] | Conversation persistence integration | ✅ 2026-12-01 | `tests/test_conversation_persistence_manual.py` (6 checks, real SQLite plus fake provider). Covers: new conversation creation; USER then ASSISTANT order; the second turn sees the persisted history with no duplicate current message; failed or rejected replies are never saved as assistant turns; an assistant save failure gives `persistence_warning`. Added 2026-12-01: an unknown conversation ID is rejected before any write or API call, and an unused new conversation is removed when context preparation fails. |
| 2.7.6 [9.2.6] | Error handling & recovery | ✅ 2026-12-01 | `tests/test_error_recovery_manual.py` (9 checks, offline fake HTTP). DeepSeek timeout, connection, 429 and 5xx count as retryable; 400/401/402, bad JSON and empty replies do not. Invalid input never reaches the network. The engine retries only transient failures, respects the attempt limit with exponential backoff, and contains client exceptions without leaking their text. Added 2026-12-01: failure results include `retryable` and a fixed `fallback_response` that is never persisted. Known gap: if DeepSeek is unavailable at start-up the engine stays disabled until restart (no re-initialization). The 60 s request timeout × 2 attempts may be slow for live conversation; tune it during 2.7.7. |
| 2.7.7 [9.2.7] | Integration & manual testing | ✅ 2026-12-01 | `tests/test_conversation_integration_manual.py` run live against DeepSeek with a scratch DB. 3 calls, about 4 s total, 1 attempt each. The first turn worked. The follow-up recalled "durian" from persisted history. Messages were saved in USER/ASSISTANT order. Safety check (reviewed by hand): asked whether it called the fire brigade, it said it can't make calls and told the user to leave and contact emergency services. |

## 2.8 AI Intelligence Expansion

| Item | Status | Notes |
| --- | --- | --- |
| Context-aware conversation | ✅ 2026-12-01 | Through the validated context pipeline (2.5.14) and the engine. Checked by `tests/test_ai_intelligence_manual.py`. |
| Memory-aware conversation | ✅ 2026-12-01 | Relevant saved memories reach the request as data (never in the system prompt), and unrelated questions don't pull them in. |
| Conversational continuity | ✅ 2026-12-01 | History carries across turns of one conversation and does not leak between conversations. Also covered live in 2.7.7. |
| Contextual response generation | ✅ 2026-12-01 | **New:** the engine adds the system-clock date, time, weekday and part of day as strictly validated situational context (`AIRequestBuilder._situational_guidance`). It can be switched off, the clock is injectable, and a failing clock never blocks a turn. Malformed values are rejected, so nothing can be injected through it. |
| User communication adaptation | ✅ 2026-12-01 | Opt-in tone and length style, topic preferences, and the self-reported cue all reach the prompt. **New:** invalid personalization no longer blocks a turn; the engine retries the request without it. |
| AI response validation | ✅ 2026-12-01 | Delivered in 2.7.4. |
| AI request & response diagnostics | ✅ 2026-12-01 | **New:** per-turn metadata in a bounded buffer: outcome, reason code, duration, attempts, tokens, truncation and context summary. Never message text. Read it with `ConversationEngine.get_turn_diagnostics()`; a summary is included in `get_status()`. Showing it on the dashboard is covered by 10.3. |

# 3. Branch 2: Safety & Security Sentinel

The software logic is complete and tested. Real camera and microphone inputs need hardware (8.6). Nothing here sends real alerts or makes calls, and every event needs human review (12.4).

**New: detection ingestion pipeline** (`surveillance/detection_pipeline.py`, `POST /api/v1/safety/detections`). Every detector, real or simulated, reports `(type, confidence)`. The pipeline then applies:
- per-type confidence thresholds;
- temporal confirmation (N hits within a time window, per zone);
- a duplicate-suppression cooldown;
- severity mapped from confidence;
- an escalation **recommendation** for HIGH/CRITICAL events.

The result is a NEEDS_REVIEW event that includes the detector's limitation. It never confirms an emergency.

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 3.1 | Patrol & zone monitoring | ✅ 2026-12-01 (simulation) / 🤖 | Zone and schedule configuration, safety checks before start, one patrol at a time, interruption with a reason. Physical patrol movement and sensor sweeps need hardware (8.3/8.6). |
| 3.2 | Unrecognized person detection | ✅ 2026-12-01 (logic) / 🤖 | Familiarity aliases that need consent (no biometrics stored); familiar vs unregistered events; a pipeline profile (2 hits within 15 s, 10-minute cooldown) noting "not recognised ≠ intruder". Camera person detection is 🤖. |
| 3.3 | Intruder verification | ✅ 2026-12-01 | Temporal confirmation in the pipeline, severity-based review priority (triage), and human review (CONFIRMED / FALSE_POSITIVE / NEEDS_FOLLOW_UP); false positives drop out of the review queue. |
| 3.4 | Visual flame / smoke detection | ✅ 2026-12-01 (logic) / 🤖 | Pipeline profiles VISUAL_SMOKE (HIGH ≥0.8) and VISUAL_FLAME (CRITICAL ≥0.85), each needing 2 hits within 10 s, plus a "never replaces a certified alarm" limitation. The camera model is 🤖. |
| 3.5 | Smoke alarm T3 detection | ✅ 2026-12-01 | **New** `surveillance/smoke_alarm_detector.py`. Real audio analysis: Goertzel tone purity at 2.7–3.7 kHz, then beep, group and T3 timing (3 × 0.5 s beeps, 1.5 s pause), giving a confidence score. Tested on synthetic alarms at 3.1 and 3.4 kHz, with noise, and against 6 negative cases (continuous tone, 2 or 4 beeps, hum, silence, fast beeps). `POST /api/v1/safety/detect/smoke-alarm` sends a positive result to the pipeline. Live microphone input is 🤖. |
| 3.6 | Scream / crash / glass-break detection | ✅ 2026-12-01 (logic) / 🤖 | Pipeline profiles with thresholds, severities and timestamps; the events form the audio event log. The audio classifier model needs a microphone and a model (🤖). |
| 3.7 | Fall detection (others) | ✅ 2026-12-01 (logic) / 🤖 | **New** `surveillance/fall_detector.py`. Temporal classifier on pose frames: a fast drop (≤1 s) followed by ≥2 s lying gives FALL_SUSPECTED with a confidence. False-positive handling: lying down slowly gives LYING_DOWN, getting up again gives RECOVERED, a short drop gives PENDING_OBSERVATION, and low-confidence keypoints give INSUFFICIENT_DATA. `POST /api/v1/safety/detect/fall`. The pose estimator (camera) is 🤖. |
| 3.8 | Dangerous action detection | ✅ 2026-12-01 (logic) / 🤖 | Pipeline profile (2 hits within 10 s; HIGH ≥0.8) and risk classification by severity. The vision model is 🤖. |
| 3.9 | Emergency escalation to owner | ✅ 2026-12-01 (simulation) | Only after a human CONFIRMED review; prioritized queue, no duplicates, attempts and retries, acknowledgement. No real notifications. |
| 3.10 | Emergency calling | ✅ 2026-12-01 (simulation) / 🤖 | Contact workflow with symbolic slots (primary, secondary, care team), CALL/TEXT, attempt history, max attempts and failure handling. Real calling needs telephony and local compliance work, which is out of scope until the owner authorizes it. |
| 3.11 | Emergency event management | ✅ 2026-12-01 | Lifecycle NEEDS_REVIEW → reviewed → ACKNOWLEDGED → CLOSED. Closing needs a review first, and closed events stay closed. |
| 3.12 | Night presence / movement watch | ✅ 2026-12-01 (simulation) / 🤖 | Opt-in night window, alert rules per observation type, and a NIGHT_MOVEMENT pipeline profile. Real motion sensing is 🤖. |
| 3.13 | Safety event database & audit trail | ✅ 2026-12-01 | Every step is audited: observation, review, escalation, contact attempts, acknowledgement, closure. Detector details are stored on the event. |
| 3.14 | Physical intervention | 🤖 / ✖ by design | Misty 2 cannot manipulate objects or physically assist anyone. Only safe-state behaviour is in scope (movement routines stop safely; ambient movement is off by default). |
| | Test | | `tests/test_safety_manual.py` (3.1–3.13 plus detector API routes; refuses to run on the real database). |

# 4. Branch 3: Companion & Interaction

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 4.1 | Conversational chat | ✅ 2026-12-01 | `ai/companion_service.py` on top of the 2.7 engine: context, memory, history, continuity, spoken replies (`speech_text`) and recovery (2.7.6). |
| 4.2 | Jokes / stories / trivia | ✅ 2026-12-01 | Fixed activity prompts with an optional topic of up to 200 characters; follow-up turns keep context. |
| 4.3 | Dance / movement routines | ✅ 2026-12-01 (simulation) / 🤖 | Two routines (`GENTLE_SWAY`, `CELEBRATION`) coordinating LED and expression, capped at 5 s, one at a time, with stop. They always end in a safe state (stopped, LED off, NEUTRAL). Simulation only; real movement is 8.3. |
| 4.4 | Copycat movement game | ✅ 2026-12-01 (simulation) / 🤖 | Five rounds, MATCH/TRY_NEXT feedback, score, cancel. The user's gesture is entered by hand; camera-based gesture recognition needs hardware (8.6). |
| 4.5 | Reading companion | ✅ 2026-12-01 | Session lifecycle, read-aloud (text not stored) and discussion. **New:** guided story continuation `continue_story()` and `POST /api/v1/reading/continue`, which starts a story or continues from the session history at a set length of 40–400 words. |
| 4.6 | Ambient presence | ✅ 2026-12-01 (simulation) | **New** `companion/ambient_presence.py`: an opt-in passive mode. Gentle expression and soft-LED behaviours that never speak, with a configurable interval of 60–1800 s. It pauses while speech, movement or playback is busy. Quiet mode: rests (SLEEPY, LED off) during quiet hours. A small look-around turn is optional and off by default. API: `GET/PUT /api/v1/companion/ambient`. |
| 4.7 | Personalized interaction | ✅ 2026-12-01 | Explicit preference memory plus opt-in communication-style and topic profiles applied to the prompt; opting out is respected. |
| 4.8 | Proactive engagement | ✅ 2026-12-01 (simulation) | Gates: opt-in, presence, quiet hours, schedule window, minimum interval, recent user activity, daily cap. **New:** a time-of-day greeting in the fixed, non-AI check-in. Real presence detection is 🤖 (5.2). |
| 4.9 | Emotional & conversational adaptation | ✅ 2026-12-01 | Only a cue the user reports, from an allowlist, applied to a single request. No emotion inference or diagnosis. |
| 4.10 | Companion session management | ✅ 2026-12-01 | Sessions, durations and opt-in AI summaries. **New:** content-free `interaction_quality` metrics: exchanges, unanswered turns, response rate, average response time, message length and gaps between turns. |
| | Test | | `tests/test_companion_manual.py` (all of 4.1–4.10). |

# 5. Branch 4: Smart Reminder System

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 5.1 | Scheduled reminders | ✅ 2026-12-01 | Create, edit, delete and cancel; one-time, daily and weekly; persisted in SQLite; validated input (timezone-aware times, priority 1–5, length limits). |
| 5.2 | Presence-aware delivery | ✅ 2026-12-01 (simulated presence) / 🤖 | Reminders that need presence wait until presence is set. Delivery states run PENDING → DELIVERING → DISPATCHED / RETRY (backoff) → FAILED after max attempts. Presence is a temporary manual input; real presence detection needs sensors (8.6). |
| 5.3 | Multi-modal escalation | ✅ 2026-12-01 (simulation) | Speech plus LED/expression by priority, cleared on acknowledge, snooze or cancel. **New:** configurable escalation (`configure_escalation`, `GET/PUT /api/v1/reminders/escalation`). An unacknowledged reminder is repeated ("Reminder again: …") every *repeat_minutes* (default 10) with a more urgent colour, up to *max_escalations* (default 2), and logged as `ESCALATED` / `LEVEL_n` events. |
| 5.4 | Context-aware timing | ✅ 2026-12-01 | Quiet-hours deferral, snooze, priority ordering. **New:** busy deferral. While the user is mid-voice-turn, a movement routine is running or Misty is speaking, only priority-1 reminders are delivered and the rest wait. |
| 5.5 | Reminder + micro-interaction | ✅ 2026-12-01 | After acknowledgement, an optional neutral spoken follow-up. It never claims a task was done. |
| 5.6 | Medication adherence tracking | ✅ 2026-12-01 | TAKEN / SKIPPED / UNCERTAIN as reported by the user (medication only). **New, bug fix:** an unacknowledged or failed *recurring* reminder used to stay stuck and never fire again. It now rolls forward to the next occurrence and records `MISSED`. **New:** `get_adherence_summary(days)` and `GET /api/v1/reminders/adherence` give per-medication counts and a user-reported taken rate, with an explicit "not verified" note. Feeding this into the monthly report is covered by 6.1. |
| 5.7 | Reminder management interface | ✅ 2026-12-01 | API list, status, edit and history; an event feed without reminder text; dashboard controls (the dashboard UI itself is reviewed in 10.5). |
| | Test | | `tests/test_reminders_manual.py` (5.1–5.7; refuses to run on the real database). |

# 6. Branch 5: Monthly Report Engine

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 6.1 | Wellness trend report | ✅ 2026-12-01 | Interaction and reminder counts, comparison with the previous full month (now also active days and missed medication). **New:** medication missed and escalation counts. No medical or psychological conclusions. |
| 6.2 | Safety audit report | ✅ 2026-12-01 | Totals by type, severity and current status, plus audit actions. No event details. |
| 6.3 | Interaction quality report | ✅ 2026-12-01 | Conversations, messages, session durations. **New:** active days, average messages per conversation, user turns without a reply, busiest local hour. |
| 6.4 | Maintenance & uptime report | ✅ 2026-12-01 | Runtime intervals and backup history. **New:** module errors and degraded-status reports per module, taken from diagnostics. |
| 6.5 | Home activity heatmap | ✅ 2026-12-01 (time) / 🤖 (spatial) | **New:** weekday × hour grid in **local time** (it used to be UTC hours only, which was 8 hours off for Malaysia), with a "not occupancy" note. Spatial (room) heatmaps need location sensing (🤖). |
| 6.6 | Natural language summary | ✅ 2026-12-01 | Local narrative plus an opt-in DeepSeek narrative from aggregates only. **New:** summary validation (`validate_ai_summary`). The AI text is discarded if it contains any number not in the report, or wording that implies a diagnosis, an emotional state, a confirmed emergency or verified medication intake. |
| 6.7 | Report generation & export | ✅ 2026-12-01 | Generation, storage, history, retrieval, JSON, CSV and **PDF** (`reportlab` 4.5.1 installed 2026-12-01; the test renders a valid PDF). |
| | Test | | `tests/test_reports_manual.py` (seeds a known month and checks every section, privacy and AI validation). |

# 7. Branch 6: Speech & Voice Intelligence

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 7.1 | Speech-to-text | ✅ 2026-12-01 (real model) | `speech/speech_to_text.py`, offline Vosk (`vosk==0.3.45`). **English model `vosk-model-small-en-us-0.15` installed** in `models/` (git-ignored) via `SPEECH_MODEL_PATH`. Real check: a 5.3 s Windows-TTS clip, "Hello Misty, please remind me to take my medicine at eight o'clock", was transcribed word-perfect in 0.85 s (confidence 1.0). **Malay:** ✖ out of scope (owner decision 2026-12-01: English only; Vosk has no Malay model). Real-voice accuracy with Misty's microphone is 🤖 (8.6). |
| 7.2 | Text-to-speech | ✅ 2026-12-01 | `speech/speech_output.py`. Speaks the Markdown-free `speech_text` from 2.7.4. Voice configuration covers speech rate 0.5–2.0, pitch 0.5–2.0 and volume 0–100 (validated). Playback control: `stop()`. Estimated SPEAKING/IDLE playback state. `RobotInterface` gained optional `set_voice` and `stop_speaking`, which the simulation implements. API: `GET/PUT /api/v1/voice/settings`, `POST /api/v1/voice/stop`. Real Misty playback is 🤖 (8.4). |
| 7.3 | Voice interaction pipeline | ✅ 2026-12-01 | New `speech/voice_pipeline.py` (`VoiceInteractionPipeline`), which `/api/v1/voice/chat` now calls; the logic used to sit in the HTTP route. Steps: WAV → VAD → STT → companion/AI → optional speech. Outcomes: RESPONDED, NO_SPEECH, LOW_CONFIDENCE (asks the user to repeat; uncertain text never reaches the AI), AI_FAILED (speaks the engine fallback), INTERRUPTED. |
| 7.4 | Voice activity detection | ✅ 2026-12-01 | `speech/voice_activity.py`. Speech and silence detection, segmentation, a minimum speech length and pause bridging. The pipeline uses it to skip STT and AI on silent audio. Live microphone capture is 🤖: in deployment audio comes from Misty 2's microphones (8.6). |
| 7.5 | Speech interaction management | ✅ 2026-12-01 | `speech/interaction_manager.py`. LISTENING → THINKING → SPEAKING, one interaction at a time, speech timeout (180 s), always released on errors. Interrupting while speaking now also stops playback. |
| 7.6 | Voice interaction optimization | ✅ 2026-12-01 | Per-stage timings (VAD, transcription, AI, listen/think/speak); a bounded metrics summary per outcome; STT real-time factor; silence short-circuit. Real latency baselines need a real model and hardware (13.5). |
| | Test | | `tests/test_speech_voice_manual.py` (7 checks: synthesized audio, fake Vosk, simulation robot, API routes). |

# 8. Branch 7: Misty 2 Hardware Integration

Real adapter: `robot/misty_real.py` (`ROBOT_MODE=REAL`). Offline test: `tests/test_misty_real_adapter_manual.py`. Hardware check: `python -m tests.hardware_misty_manual read|visual|speech|move`. First run on a real Misty 2 (software 2.0.2.11660) on 2026-12-01; owner observations are noted below. Safety: speed capped at 20%, drive commands auto-stop after 1.5 s, stop on disconnect.

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 8.1 | Connection management | 🔶 | Connect verified on hardware; disconnect/reconnect tested offline only. |
| 8.2 | Misty API integration | 🔶 | REST calls work; error handling tested offline only. |
| 8.3 | Movement integration | ✅ 2026-12-01 | Owner confirmed both left and right turns. |
| 8.4 | Speech output integration | ✅ 2026-12-01 | Owner confirmed Misty spoke and the second sentence was cut off. |
| 8.5 | LED & expression integration | ✅ 2026-12-01 | Owner reported the light/face stage works. |
| 8.6 | Sensor integration | 🔶 | **Microphone:** push-to-talk written (`scripts/talk_to_misty.py`, `MistyRealRobot.record_audio`, `speech/audio_convert.py`), tested offline (`test_robot_listening_manual`); **not yet tried on hardware**. "Hello Misty" wake word added (`--wake`): detected on the laptop from 4 s clips; also not yet tried on hardware. Camera ⬜ / 🤖. |
| 8.7 | Robot state monitoring | 🔶 | Battery and version read from hardware (battery health 26%: worn). |
| 8.8 | Simulation-to-hardware compatibility | 🔶 | Starts in REAL mode; owner reported the dashboard working. Still simulation-only: movement routines, copycat, ambient, proactive check-ins, reminder light notices, patrol, night watch, person observation, escalation, simulated presence. |

# 9. Branch 8: Backend, API & Control Layer

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 9.1 | Backend foundation | ✅ 2026-12-01 | `main.py` starts and stops every service cleanly. Verified by a real start-up and shutdown under the API in `tests/test_backend_api_manual.py`. |
| 9.2 | API layer | ✅ 2026-12-01 | FastAPI with strict request models (unknown fields rejected) and errors normalized to 401/403/404/409/422/429/503. |
| 9.3 | System control | ✅ 2026-12-01 | **New:** `GET /api/v1/system/modules` and `POST /api/v1/system/modules/{module}` `{"action": "start"\|"stop"}` for the reminder scheduler, proactive scheduler and ambient presence, without a restart. Robot mode is shown read-only (changing it needs a restart). |
| 9.4 | Feature coordination | ✅ 2026-12-01 | Chat with speech, reminders, safety detections and activities are exercised end-to-end through the API; errors propagate as HTTP codes. |
| 9.5 | System status interface | ✅ 2026-12-01 | Module, AI, robot, database, speech and reminder status in `/api/v1/status`. |
| 9.6 | User configuration | ✅ 2026-12-01 | Individual settings routes plus a **new** single overview `GET /api/v1/settings`: robot mode, quiet hours, style, topics, proactive, night monitoring, voice, ambient, reminder escalation. |
| 9.7 | Backend security | ✅ 2026-12-01 | Loopback only; fails closed without a token of at least 32 characters. **New** (`backend/security.py`): an optional read-only **viewer** token (`BACKEND_VIEWER_TOKEN`, GET only) with admin-only routes enforced; lockout after repeated failed logins (429); a metadata-only API audit (`/api/v1/system/api-audit`: role, method, route template, status, duration; no bodies or tokens); security headers. **Owner action:** run `python scripts/create_api_token.py` once to add `BACKEND_API_TOKEN` to `.env` (it is currently missing, so the dashboard can't connect). |
| | Test | | `tests/test_backend_api_manual.py` (real runtime with a fake AI). Also fixed: an SQLAlchemy warning in diagnostics retention. |

*Name clash note: master 9.2 "API Layer" is not the same as code section 9.2.x (the conversation engine = master 2.7.x).*

# 10. Branch 9: Monitoring Dashboard & System Management

`backend/static/dashboard.html` (open `http://127.0.0.1:8000/dashboard`). **New** "Control centre" section. All dynamic values are written with `textContent`, and the control centre never sees the token.

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 10.1 | System dashboard | ✅ 2026-12-01 | Overall and per-module health, robot, AI and database status. |
| 10.2 | Robot dashboard | ✅ 2026-12-01 | **New:** live robot state tiles plus commands: **Safe stop** (routines, motion, speech, LED off, neutral face), expression and LED colour. API: `GET /api/v1/robot`, `POST /api/v1/robot/stop`, `/expression`, `/led` (admin only). |
| 10.3 | AI dashboard | ✅ 2026-12-01 | **New:** provider status, turn success rate, latency, tokens, retries, response-processing adjustments and rejections, voice turns, and a recent-turns table (`GET /api/v1/ai/diagnostics`; metadata only). |
| 10.4 | Safety dashboard | ✅ 2026-12-01 | Event review, lifecycle and escalation panels, plus **new** detection-pipeline statistics per type (received, recorded, low confidence, awaiting confirmation, duplicates suppressed). |
| 10.5 | Reminder dashboard | ✅ 2026-12-01 | Active reminders, lifecycle feed, plus **new** escalation settings and a 30-day medication adherence table. |
| 10.6 | System logs interface | ✅ 2026-12-01 | Filterable diagnostics (module and error type) plus a **new** API activity log filterable by status class, for investigating events. Raw log files are deliberately not served, for privacy. |
| 10.7 | Configuration dashboard | ✅ 2026-12-01 | Quiet hours, style, topics, proactive and night monitoring settings, plus **new** start/stop for background modules, voice (rate, pitch, volume) and ambient presence settings. |
| | Test | | `tests/test_dashboard_manual.py`: every API path the page calls (68) exists; both scripts pass `node --check`; robot and AI routes work on a real runtime. Also checked by hand in a browser against a live local server on 2026-12-01: connected, loaded every panel, applied an expression, no console errors. |

# 11. Branch 10: Additional Sensors & Hardware Expansion (Gen 2)

✖ **Out of scope: ignored by owner decision. No code is to be written for this branch.** (11.1 Thermal fire verification, 11.2 Gas detection, 11.3 External sensors, 11.4 Physiological monitoring, 11.5 Expanded robotics.)

# 12. Branch 11: Privacy, Security & Safety Governance (cross-cutting)

This branch is applied progressively. It is not a final feature.

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 12.1 | Privacy management | ✅ 2026-12-01 | Data minimization, plus metadata-only diagnostics and audits (exception text never stored, verified). **Owner retention policy (decided 2026-12-01), runs automatically once a day:** IMPORTANT data is kept **6 months** (saved memories in use, medication reminders and history, closed safety events). EVERYDAY data is kept **1 month** (chat history, switched-off memories, finished general reminders and history, diagnostics). Open safety events and active reminders are never deleted. Every deletion is audited. Code: `memory/retention_service.py` (`apply_standard_policy`, `RetentionScheduler`). Controls: `.env` `RETENTION_ENABLED` / `RETENTION_IMPORTANT_DAYS` / `RETENTION_EVERYDAY_DAYS`, the `retention_scheduler` module switch, and `POST /api/v1/system/retention/standard` (dry run by default). |
| 12.2 | Database protection | ✅ 2026-12-01 | Integrity-checked local backups, read-only verify, path-traversal and outside-project protections (tested). **Fixed 2026-12-01:** SQLite handles were never closed, which locked backup files on Windows, and the backup folder was created *before* the inside-project check. Also loopback-only API, admin/viewer tokens and lockout (9.7). Off-device copies are up to the owner. |
| 12.3 | AI safety | ✅ 2026-12-01 | Context validation (2.5.13), response validation (2.7.4), uncertainty and safety-boundary rules in the system prompt (verified, and checked live in 2.7.7), prompt-injection resistance (memory as data, echo rejection). |
| 12.4 | Surveillance safety | ✅ 2026-12-01 | Every detection is unverified, with temporal confirmation and false-positive handling (3.x); human review before escalation; limitations attached to each event. |
| 12.5 | Operational safety | ✅ 2026-12-01 (simulation) | Movement safety, robot safe stop (10.2), routines always end in a safe state, ambient movement off by default. Hardware is 🤖. |
| 12.6 | Data management | ✅ 2026-12-01 | Export, confirmed deletion, memory management and retention, all with metadata-only audit records. |
| | Test | | `tests/test_governance_manual.py`. |

Standing rules: never log, print or expose `.env` secrets. No live-provider calls in offline tests. AI output is validated before use.

# 13. Branch 12: Testing, Integration & Deployment (continuous)

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| 13.1 | Unit testing | ✅ 2026-12-01 | 44 offline tests; run them all with `python -m tests.run_all_tests` (fresh temporary database each run). |
| 13.2 | Integration testing | ✅ 2026-12-01 | AI + memory (2.7.5, 2.8), AI + speech (7.3), AI + robot (4.1), safety, reminders and reporting through the real runtime and API (`test_backend_api_manual`, `test_system_scenarios_manual`). |
| 13.3 | System testing | ✅ 2026-12-01 | Bootstrap suite, plus real runtime start/status/shutdown under the API, module stop/start. |
| 13.4 | Simulation testing | ✅ 2026-12-01 | End-to-end scenarios: smoke alarm heard → review → escalation → contact → acknowledge → close; a medication day; companion continuity. |
| 13.5 | Performance testing | ✅ 2026-12-01 (software) | On this laptop with a fake AI: status p95 ≈ 7 ms, chat turn p95 ≈ 17 ms (excluding DeepSeek's own latency), reminder list p95 ≈ 5 ms, detection p95 ≈ 3 ms, 88 MB RSS with no growth under load; the T3 detector runs about 200× faster than real time. Live DeepSeek turns took about 1.3 s each (2.7.7). |
| 13.6 | Reliability testing | ✅ 2026-12-01 | AI outage (now **503** with retry hint and fallback; it was wrongly 422 because "provider" matched "provide"), AI exceptions, database failure, robot disconnect/reconnect, worker restart: all fail cleanly and recover. |
| 13.7 | Hardware validation | 🤖 | Needs a real Misty 2. |
| 13.8 | Deployment | ✅ 2026-12-01 | **New** `README.md` covers setup, `.env`, the token script, run, dashboard, tests, maintenance and principles; plus `backend/README.md`, `docs/BACKUP_AND_RECOVERY.md` and `docs/SPEECH_SETUP.md` (reviewed and updated). |

---

# 14. Master development sequence (ordering view)

| Phase | Area | Master sections | Status |
| --- | --- | --- | --- |
| 1 | Configuration, monitoring, robot abstraction, bootstrap | 2.1–2.4 | ✅ |
| 2 | Database, memory, context | 2.5 | ✅ |
| 3 | DeepSeek integration | 2.6 | ✅ (live re-check pending) |
| 4 | AI conversation engine | 2.7, 2.8 | ✅ |
| 5 | Speech & voice | 7 | ✅ (offline; real model is the owner's step) |
| 6 | Companion & interaction | 4 | ✅ (simulation) |
| 7 | Smart reminders | 5 | ✅ (simulated presence) |
| 8 | Safety & security sentinel | 3 | ✅ logic / 🤖 sensors |
| 9 | Backend & API | 9 | ✅ |
| 10 | Monitoring dashboard | 10 | ✅ |
| 11 | Monthly report engine | 6 | ✅ |
| 12 | Real Misty hardware | 8 | 🔶 in progress on real robot |
| 13 | Testing, validation, deployment | 13 | ✅ (13.7 🤖) |
| 14 | Gen 2 hardware | 11 | ✖ out of scope |

The sequence is the intended order, not a strict dependency graph. 🔷 items move to ✅ only after a dedicated manual test is written and passes, at which point this file is updated.

# Owner requirements 2026-12-07: always-on assistant, timeline, new dashboard

| # | Requirement | Status | Notes |
| --- | --- | --- | --- |
| R1 | Microphone always on for "Hello Misty" | 🔶 built, not yet tried on hardware | `assistant/misty_assistant.py` starts automatically in REAL mode (`ASSISTANT_ENABLED`). 4 s clips; nothing before the wake phrase is shown, saved or sent. Misty cannot hear while it is speaking. |
| R2 | Asks what to do; blue light while capturing the request | 🔶 | "Hi! What can I do for you?" (or "Yes? I'm working on …" when busy). |
| R3 | Green while working, still listening | 🔶 | Dim white = waiting, blue = listening, green = working. |
| R4 | Interruption decided by importance tiers | ✅ offline | Full event catalogue in `assistant/tiers.py` (28 event kinds, each in exactly one tier; every safety-detection type maps to a tier-1 kind and makes Misty react). `assistant/timeline.py`: 1 safety, 2 health, 3 user requests, 4 background; higher tier pauses, paused task resumes ("Now, back to …"); same tier waits. `tests/test_task_timeline_manual.py`, `tests/test_misty_assistant_manual.py`. |
| R5 | Editable task timeline of overlapping blocks | ✅ offline | Add/move/resize/re-tier/cancel via API and dashboard; overlaps shown; saved in SQLite (`assistant/task_store.py`). |
| R6 | Human-like reactions while acting | 🔶 | `assistant/reactions.py`: face, LED, head tilt and arm gestures per moment (wake, listening, thinking, joke, reminder, paused, done, low battery). Head/arms added to the real adapter; not yet seen on hardware. |
| R7 | Robot care: obstacle avoidance, charging reminder | 🔶 | Charging reminder (below 20 %, critical below 10 %, repeats at most every 30 min) tested offline. Obstacle avoidance relies on Misty's built-in hazard system (bump and distance sensors stop driving) plus the 20 % speed cap and 1.5 s auto-stop. |
| R8 | Notifications panel; web-app dashboard, black & white, Misty logo | ✅ browser-checked | Toolbar, sidebar with 10 pages, notifications bell and page, assistant + timeline page. Logo: minimalist white-on-black MISTYCARE wordmark (`backend/static/misty-logo.svg`). |

## Owner requests 2026-12-07 (second set)

| # | Request | Status | Notes |
| --- | --- | --- | --- |
| S1 | LED colours that don't clash with Misty's own; no dim white; Help page | ✅ offline / browser | `assistant/led_scheme.py`: purple breathe = waiting, blue pulse = listening, cyan = thinking, green = working, magenta = reminder/paused, yellow pulse = low battery, fast red flash = alert, solid red = fault. Misty's 9 built-in meanings are listed too. MistyCare leaves the LED alone while charging (orange shows) and during face training. Dashboard **Help** page: lights, voice commands, tiers, safety, troubleshooting. |
| S2 | How faces are captured | ✅ offline | `assistant/faces.py`: no upload. The person stands in front of Misty; Misty's built-in face training learns the face (consent required), and MistyCare confirms success or failure aloud. Recognition via Misty's WebSocket: known people are greeted, unknown people become a tier-1 detection. Dashboard **Faces** page. Read-only check: Misty already knows 2 faces. |
| S3 | Read status aloud with fitting reactions | ✅ offline | `assistant/announcer.py`. Notifications can carry speech. Safety alerts are spoken immediately with a panic or worried face ("Fall detected! Someone please help!"). Face training, recognition, the assistant being ready and battery are spoken; repeats are suppressed for 2 minutes. New faces: PANIC, WORRIED, SAD, SURPRISED. |
| S4 | Colour indicators on a black & white theme | ✅ browser | Green/amber/red badges, tier colours (red/orange/blue/grey), LED swatches. |
| S5 | Manual controls in the dashboard | ✅ browser | **Manual control** page: type a request, ask Misty to listen now, make Misty say something, stop speaking, head and arm sliders, LED-state and reaction buttons, safe stop. |
| | Test | | `tests/test_faces_status_manual.py`; 49 offline tests pass. Not yet tried on the real robot. |
| S6 | Misty moves by itself, chosen by DeepSeek, without hitting anything | ✅ offline | `assistant/motion.py`. DeepSeek may end a reply with one `[action: …]` tag from a fixed menu (nod, shake head, tilt head, look around, wave, raise arms, shrug, hug pose, turn left/right, come closer, back up, wiggle, dance); the tag is never spoken. Wheel moves need a valid time-of-flight reading of at least 0.5 m in that direction (read from Misty's sensors over its WebSocket), a 10 s gap since the last wheel move, not charging, no active safety alert, and autonomy switched on (`AUTONOMOUS_MOVEMENT`, dashboard toggle). Speed is capped at 20 %, each step is at most 1.2 s, and every move ends in a stop. Misty's bump and drop-off sensors still apply. `tests/test_motion_manual.py`. Not yet tried on the real robot. |

## Owner request 2026-12-08: pet-like autonomy

"Let it move freely like a pet ... face the person when we call it ... look at the user, shake hands, drive towards the user, follow the user ... autonomy and automation, not a command-only robot."

| # | Behaviour | Status | Notes |
| --- | --- | --- | --- |
| P1 | Turn towards whoever says "Hello Misty" | ✅ offline, ⏳ calibrate on robot | `assistant/pet_behaviour.py` + live sensor feed `robot/misty_sensors.py` (one WebSocket: IMU yaw, voice direction, face position, distance/edge sensors). Voice direction = peak of Misty's `voiceActivityPolar` (its `degreeOfArrivalSpeech` stayed at 90 on the owner's robot); room noise is ignored by needing the peak to stand ≥ 25 above the average. Within 25° Misty just turns its head; beyond that it glances, then turns its whole body using the IMU, then looks straight on. Which angle is "front" is set by `DOA_FRONT_DEGREES` / `DOA_LEFT_IS_POSITIVE`; run `python -m tests.hardware_misty_manual doa` to measure them. |
| P2 | Look at the person | ✅ offline | Misty's face *detection* (where faces are, no identity) keeps the head on the nearest face while awake; reactions keep that head direction during gestures. `FACE_LEFT_IS_POSITIVE` from the `doa` stage. |
| P3 | Come here / drive towards the user | ✅ offline | "Come here", "come to me". Faces the person, then rolls forward in 0.8 s steps, re-checking distance and drop-off sensors before every step; stops at about 0.75 m or at anything closer; no data = no drive. |
| P4 | Follow me | ✅ offline | "Follow me" / "come with me". Keeps turning towards the face and steps forward while there is more than 0.75 m free; "stop", "stay" or any alert ends it at once; gives up after 20 s without a face ("I lost you. I'll wait here."), 3 minutes at most. DeepSeek can't start this on its own. |
| P5 | Handshake | ✅ offline | "Shake my hand". Faces the person, right arm out for 3 s, "Nice to meet you!", arm down. |
| P6 | Signs of life | ✅ offline | While awake and idle: glances, head tilts, a look towards new voices every 15–35 s; while resting (purple): a small sleepy head move every 2–5 min. Nothing runs while Misty is speaking, listening or moving. |
| P7 | Misty decides by itself | ✅ offline | DeepSeek may now also choose `face_person`, `approach` or `handshake` at the end of a reply (same safety checks); its existing move menu still applies. |
| P8 | Controls | ✅ offline | Dashboard **Manual control**: come here, follow me, shake hands, look at me, stay (on/off now = Patrol mode, see M3). API `GET/PUT /api/v1/robot/pet`, `POST /api/v1/robot/pet/behaviour`; **Safe stop** also ends them. `PET_BEHAVIOUR=false` in `.env` turns it all off. |
| | Test | | `tests/test_pet_behaviour_manual.py` and a new section in `tests/test_misty_assistant_manual.py`; 51 offline tests pass. Hardware stages: `doa` (no driving) and `pet --i-am-watching`. Not yet tried on the real robot. |

## Owner request 2026-12-08 (later): curves, speed, one Patrol mode

"It can walk in curves / control its moving speed (Misty's own drive page) ... give it the ability on self movement, then put the whole thing under patrol mode, so we don't need different modules."

| # | Change | Status | Notes |
| --- | --- | --- | --- |
| M1 | Curved driving | ✅ offline | Every drive can combine forward and turning speed. New moves `curve_left` / `curve_right`; "follow me" curves towards the person; roaming wanders in gentle curves. |
| M2 | Speed setting | ✅ offline | `motion.speed` 0.2–1.0 (slow–fast slider, `MOTION_SPEED` in `.env`, `PUT /api/v1/robot/speed`) scales every self-movement, pet behaviour and drive-pad move **within** the `MISTY_MAX_SPEED_PERCENT` cap (20 %). Raising the cap stays the owner's decision. |
| M3 | One Patrol mode switch | ✅ offline | Replaces "Let Misty move by itself" and the separate pet switch. Patrol on = Misty may use its wheels by itself: roaming, turning its body to a caller, DeepSeek-chosen moves. Patrol off = it moves only when asked (voice, dashboard); head/arm life continues. Off at start-up (`PATROL_MODE=false`; the old `AUTONOMOUS_MOVEMENT` name still works) so Misty never drives off a table. |
| M4 | Roaming | ✅ offline | While resting (purple), idle, off the charger and above 20 % battery: wander 20–40 s, pause 30–90 s and look around. Cruises with >1 m free, curves towards the roomier side (left/right range sensors) at 0.5–1 m, stops and turns away below 0.5 m, backs off a drop-off first, rests if boxed in. Stops at once when called, on "stop"/"stay" (then stays 60 s) and on any alert. |
| M5 | Drive pad | ✅ browser | Dashboard **Manual control → Drive**: 3×3 pad like Misty's page (corners = curves), hold to drive, release to stop, page close/blur stops; `POST /api/v1/robot/drive`. Same sensor checks (35 cm forward/back, 25 cm to turn, drop-offs, charging, alerts). |
| M6 | Patrol actually roams (fix, owner report "patrol mode is on, but Misty is not moving") | ✅ offline | Cause: Misty's web server was timing out (dashboard battery polling + camera pictures), the 5-minute battery read failed and an unknown battery blocked roaming. Fix: battery from the sensor feed first, cached REST reads (30 s), retry after 30 s; unknown battery no longer blocks (known low <20% or charging still do); a failed request always returns Misty to rest; camera uses 320×240 pictures every 2.5 s and backs off 10 s / 60 s when Misty is busy. Dashboard shows "patrol waiting: …" with the reason. |
| | Test | | `tests/test_pet_behaviour_manual.py` (patrol, drive pad, speed) and `tests/test_motion_manual.py` (curves, speed, asked vs self-chosen); 51 offline tests pass. Not yet tried on the real robot. |

## Owner request 2026-12-08 (later): every Misty sensor always on

| # | Sensor | Status | Notes |
| --- | --- | --- | --- |
| A1 | Camera | ✅ offline | Face recognition starts with MistyCare in REAL mode, silently (`FACE_RECOGNITION_AT_START=true`), and gives both who and where (head tracking). If it can't start, plain face detection runs instead. Misty's face training pauses recognition, so it is switched back on after every training. It can still be turned off on the **Faces** page. Unknown faces stay a tier-1 detection, at most once per 10 minutes. |
| A2 | Microphone | ✅ (already) | Always recording for "Hello Misty"; its voice direction feeds turn-to-caller. |
| A3 | Distance, edge, IMU | ✅ (already) | Live feed for patrol, approach, follow and the drive pad. |
| A4 | Touch (head, chin, scruff) | ✅ offline | Head pat: love face, leans into the hand, "That feels nice!"; chin: "Hee hee, that tickles!". Stops roaming; words at most every 20 s. |
| A5 | Bumpers | ✅ offline | Any bump: stop at once, end roaming/follow/approach (rest 60 s), "Oops! Sorry.", then ease 0.5 s away if that side is clear. Misty's own hazard stop still applies. |
| A6 | Hazard system, battery | ✅ offline | Misty's hazard state (drive stopped, which bumper/distance sensor) and battery charge are read live. |
| A7 | Dashboard | ✅ offline | **Manual control → Sensors (always on)**: one badge per stream (live / waiting / last seen). The old Safety-page "Patrol plan (simulation)" now points to Patrol mode. |
| | Test | | `tests/test_pet_behaviour_manual.py` (feed parsing, touch, bump), `tests/test_faces_status_manual.py` (quiet start, restart after training, detection call); 51 offline tests pass. Camera safety detection: see C1-C6 below. |

## Owner approval 2026-12-08 ("OK camera"): camera safety and mood

| # | Item | Status | Notes |
| --- | --- | --- | --- |
| C1 | Packages and models | ✅ | `mediapipe` 1.3.0 (with opencv-contrib, numpy, matplotlib) and `onnxruntime` 1.32.0 in `.venv` (`requirements-vision.txt`); models in `models/vision` (not in git): MediaPipe pose lite 5.8 MB, BlazeFace 0.2 MB, FER+ 35 MB. Load 0.7 s, analysis ~20 ms per picture. |
| C2 | Pictures from Misty | ✅ hardware (read-only) | `MistyRealRobot.take_picture()` (`GET /api/cameras/rgb`, Base64, 640x480). Checked live: 35 KB JPEG in 1.7 s. Kept in memory only, never saved or sent. |
| C3 | Fall | ✅ offline | `assistant/vision.py`: torso angle/height from pose. The existing `FallDetector` handles fast sequences; at Misty's ~0.6 pictures/s a second rule counts upright -> lying clearly lower (hips ≥ 0.15 lower in the picture) for 8 s+ within 20 s. Goes to the detection pipeline as FALL_SUSPECTED: tier 1, spoken "Fall detected! Someone please help!" with the panic face. Reported at most every 2 minutes. Guards: never seen upright, bending, reclining at the same height, low keypoint confidence. |
| C4 | Lying still / unwell | ✅ offline | Lying 2 minutes without a fall -> tier-2 check-in "Are you just resting, or do you need help?" (at most every 30 min); Misty then listens for the answer. |
| C5 | Mood (sentiment) | ✅ offline | FER+ emotions on the largest face. Sad/fear/disgust in 3 of the last 5 faces -> tier-2 check-in "You look a little down ... Are you okay?" (every 30 min at most, not while talking with Misty); clearly happy -> Misty smiles back (every 10 min at most). |
| C6 | Controls | ✅ offline | Starts with MistyCare in REAL mode (`VISION_ENABLED`, `VISION_INTERVAL_S`); dashboard **Manual control → Sensors**: on/off and live status (pictures analysed, posture, mood); `GET/PUT /api/v1/vision`. Hardware stage `python -m tests.hardware_misty_manual vision`. Not attempted: fire/smoke by camera (smoke-alarm sound detection covers it) and "dangerous action". |
| | Test | | `tests/test_vision_manual.py` (falls at real frame rate, false-alarm guards, lying still, mood, plumbing, real models); 52 offline tests pass. Still to check on the robot: falls/mood with a person, and whether taking pictures disturbs Misty's face recognition. |

# Codex work audit (2026-12-01)

- The project was **not a git repository**, so there is no diff. Changes were reconstructed from file timestamps. The owner's last own work was at 2026-11-30 23:00 (local); Codex changed or created about 70 files between 23:18 and 02:12.
- Codex stopped working on 9.2.4 partway through and implemented simulation code across branches 2–9, 12 and 13 in a single pass. **It added no test files.**
- It introduced a start-up regression (`Config.BASE_DIR`), now fixed.
- Its version of this roadmap described its own work as untested; that was accurate. Its numbering was inconsistent with the master roadmap and has been replaced.

## Owner request 2026-12-09: perception, objects, patrol by voice, conversation log

| # | Item | Status | Notes |
|---|------|--------|-------|
| S1 | Patrol by voice | ✅ offline | "go into patrol mode" / "patrol the house" / "stop patrol" switch patrol mode (it used to go to the AI chat, which answered "I don't have a patrol mode"). Starts a wander at once; on the charger Misty says it will start once taken off. Awake (blue) now holds patrol back only 45 s after the last conversation instead of 10 minutes. |
| S2 | AI knows Misty's body | ✅ offline | DeepSeek prompt gets Misty's real abilities (camera, objects, sensors, patrol, find/follow/come) and a live sensor summary, so it no longer says it lacks them. |
| S3 | Real-time object recognition | ✅ offline, hardware check pending | Misty's own on-board detector (`/api/objects/detection/start`, ObjectDetection events, ~80 everyday things) runs on the robot in real time; no pictures over Wi-Fi. Hardware stage `python -m tests.hardware_misty_manual objects`. `OBJECT_DETECTION=false` turns it off. |
| S4 | Find someone | ✅ offline | "find a person / look for someone / move towards him": head sweep, then 45° body turns, until a face or detected person is seen; then approach (safe distance). Follow also keeps going on a detected person when the face is lost. |
| S5 | Sensors always on | ✅ offline | Face/object detectors and face recognition are switched on again at every sensor-feed reconnect (survives a Misty restart); camera checks can no longer be switched off from the dashboard/API. |
| S6 | Perception and reactions | ✅ offline | `assistant/perception.py`: greets people it knows by name (30 min), stops wandering to look at a person, says hello to cats/dogs (10 min), explains safety stops; silent while talking/listening/busy. "What do you see?" answers from the live sensors. Dashboard **Manual control → What Misty perceives**; `GET /api/v1/perception`. |
| S7 | Conversation log | ✅ offline | **Conversation data** moved from Personalisation to Manual control, with a **View** button that shows the messages. |
| S8 | Blue whenever awake, also while patrolling | ✅ offline | Misty now starts awake (blue) instead of resting (purple), and stays blue, patrolling or not, until 10 minutes pass without a spoken command; then purple ("Hello Misty" only). Patrol runs in both colours. |
| S9 | Weak distance readings (fix, "can't move even in patrol mode", "says coming but doesn't move") | ✅ offline | Live check 2026-12-09: front sensors reported status 102 (signal too weak) at 0.05-0.4 m in open space, so Misty thought a wall was in front, refused to turn, and "come here" said "arrived" at once. Status-0 readings are trusted; weak readings only count below 0.12 m; Misty's own hazard system and bumpers still stop it. Patrol now backs up before turning when too close to turn. |
| S10 | Several tasks at once | ✅ offline | Each task holds the body parts it needs (`assistant/actuators.py`: wheels, head, arms, voice). Tasks with different parts run together (follow me + tell a joke, wave + drive); the same part takes turns by tier; a more important task pauses only the tasks it shares a part with; a safety alert takes every part. Gestures skip a head/arms another task is using; "stop" stops everything; patrol only waits for tasks that use the wheels. Dashboard shows all running tasks. |
| S11 | "Can't read my distance sensors" | ✅ offline | Misty repeats an unchanged distance reading only every 1-2 s; readings older than 1 s were thrown away. Now 2.5 s. (The camera ReadTimeout lines are the fall/mood pictures, not the distance sensors.) Tests now log to a temporary file instead of the real server log. |
| S12 | Tracks never turned next to furniture | ✅ offline | Live check 2026-12-09: front-right 0.06-0.11 m, wall 0.27 m behind. Turning in place needed 0.25 m in front and reversing 0.4 m behind, so every wheel command was refused. Turning in place now only needs 5 cm (it doesn't move Misty forward); reversing needs 25 cm. |
| S13 | Escape the free way instead of stopping | ✅ offline | `PetBehaviour.escape()`: when close to something (patrol, bumpers) Misty checks the room front, back, left and right and moves the free way: on if the front is open, turn to the open side, reverse a little then turn, or any turn that works; it only waits when nothing is free. After a bump patrol carries on after 10 s instead of 60 s. |
| S14 | Keep listening, keep the light on | ✅ offline | Misty switches its own recording light off after each clip and the clip download left gaps. The colour is now put back when each clip stops, and the next clip starts straight away while the last one downloads in the background, so the light stays blue/purple and listening is continuous. |

---

## Owner request 2026-12-30: AIstyCARE

| # | Request | Status | What was built |
| --- | --- | --- | --- |
| N1 | Name and logo | ✅ offline, ⏳ wake phrase on robot | AIstyCARE / Aisty everywhere a person sees or hears it; UTeM and FAIX logos. "Aisty" is not in the offline speech model, so `assistant/identity.py` accepts what the model writes instead ("ice tea", "icy", "eyes the", "i see" ...). All 36 synthetic "Hello Aisty" clips matched and none of 45 ordinary phrases did; the variants were chosen from those same clips, so real voices through the robot's microphone still need checking. Internal names (class names, `MISTYCARE_*` settings, `data/mistycare.db`, the folder and GitHub repository) are unchanged. |
| N2 | Navy theme | ✅ browser | `backend/static/dashboard.css`. |
| N3 | Navigation as stems and leaves | ✅ browser | 7 stems (Home, Live, Daily care, Companion, Safety, Robot, System), 23 leaves, sections as tabs. |
| N4 | Input & Output panel | ✅ offline / browser | `monitoring/activity.py`: every robot command, sensor message, request, AI step and dashboard action, live. In memory only, administrator token only. Speech before the wake phrase shows only as "heard talking", never the words. |
| N5 | One section per feature | ✅ browser | The long "Body, lights and reactions" panel is now seven panels. |
| N6 | Thinking process | ✅ offline, ⏳ real DeepSeek | Every step from request to action, plus the reasoning text DeepSeek returns (`reasoning_content`), never stored. Switch for faster answers without it. Tested with a stand-in AI, not yet with the live service. |
| N7 | Homecare features | ✅ offline, ⏳ on robot | `homecare/`: water goal and reminders, daily check-in (mood, sleep, pain, water), readings (blood pressure, temperature, sugar, pulse, oxygen, weight), meals, guided stretch / arms / breathing with movement, three brain games, shopping and to-do lists, family messages both ways, morning briefing, evening summary, emergency card, 7-day charts. Routines are off until switched on and respect quiet hours. No diagnosis; Aisty never calls anyone. Kept 180 days; finished notes 30 days. |
| N8 | Everything working | ✅ offline | 55 offline tests pass (`python -m tests.run_all_tests`, now run four at a time); new: `tests/test_homecare_manual.py`, `tests/test_live_activity_manual.py`. Main dashboard controls exercised in a browser against the simulation. |
| N9 | 3D and motion | ✅ browser | `backend/static/aisty3d.js`: live 3D Aisty that mirrors the face, light, head, arms and wheels commands. No library or download. |
| N10 | Use Misty's built-in actions, images and sounds | ✅ offline / browser, ⏳ on robot | `robot/builtins.py`: the 29 actions, 29 images and 29 sounds in the owner's picture, plus the built-in "sad" action; names read from the robot itself. They start by themselves in fitting moments (`BUILTIN` in `assistant/reactions.py`: hi, think, oops, surprise, cute, hug, party, concerned, sad, sleep), the AI can choose 13 friendly ones, and all are buttons under Robot, Actions & sounds. AIstyCARE's own gestures remain only where none fits or as the fallback. The status light is put back after each action, Aisty stays still while listening, alerts keep the red light. Actions can be edited on the robot, so a script with any driving command is refused. Test: `tests/test_builtins_manual.py`. |

"Stop Aisty" in the toolbar now also ends a running exercise, game or task. Simulation mode now runs typed requests and tasks (without a microphone).
