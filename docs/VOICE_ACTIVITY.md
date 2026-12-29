# Voice activity analysis

The standalone energy-based detector is available through the authenticated local API and dashboard. `POST /api/v1/voice/activity` accepts JSON containing `audio_wav_base64`. The payload must encode uncompressed PCM16 WAV, mono or stereo, 8–48 kHz, no longer than 120 seconds, and no larger than 4 MB. The dashboard provides the same flow for a user-selected WAV file.

The detector reports speech-like energy intervals using its configured RMS threshold, frame duration, minimum speech frames and end-silence frames. Results contain duration, frame counts, threshold and interval boundaries. Energy classification does not establish that a sound is speech, identify a speaker, transcribe words, or indicate emotion. Audio bytes and derived intervals are not persisted by this endpoint.

No microphone is opened by AIstyCARE. The dashboard reads a selected file in the browser, sends it to the loopback API for analysis, and displays only the resulting interval metadata. Automatic VAD-triggered listening and microphone capture remain future integration work.
