# ==========================================
# MISTYCARE - SPEECH-TO-TEXT
# Roadmap 7.1
# ==========================================

"""Offline WAV transcription through an optional Vosk model.

Audio is never stored or logged. No cloud speech service is used.
The recognizer backend is injectable so the service can be tested
without the optional ``vosk`` package or a downloaded model.
"""

import io
import json
import math
import time
import wave

from monitoring.logger import setup_logger


class SpeechToTextService:
    """Transcribe caller-supplied WAV bytes without persisting audio."""

    MAX_AUDIO_BYTES = 4_000_000
    MAX_DURATION_SECONDS = 120
    CHUNK_FRAMES = 8000

    STATUS_TRANSCRIBED = "TRANSCRIBED"
    STATUS_NO_SPEECH = "NO_SPEECH_RECOGNIZED"
    STATUS_LOW_CONFIDENCE = "LOW_CONFIDENCE"

    def __init__(self, model_path=None, backend=None, min_confidence=0.5):
        """
        Parameters:
            model_path: directory of a Vosk-compatible model.
            backend: object exposing ``Model`` and ``KaldiRecognizer``
                (defaults to the ``vosk`` package when installed).
            min_confidence: average word confidence below which a
                transcript is reported as LOW_CONFIDENCE.
        """
        self.logger = setup_logger("MistyCare.SpeechToText")
        if (
            not isinstance(min_confidence, (int, float))
            or isinstance(min_confidence, bool)
            or not 0 <= min_confidence <= 1
        ):
            raise ValueError("min_confidence must be between 0 and 1.")
        self.model_path = model_path
        self.min_confidence = float(min_confidence)
        self._backend = backend
        self.backend = "Unavailable"
        self.model = None
        self.backend_available = False
        self.initialized = False
        self._stats = {"requests": 0, "transcribed": 0, "no_speech": 0,
                       "low_confidence": 0, "errors": 0, "audio_seconds": 0.0,
                       "processing_seconds": 0.0}

    # ==========================================
    # LIFECYCLE
    # ==========================================

    def _load_backend(self):
        if self._backend is not None:
            return self._backend, "Injected offline backend"
        import vosk  # Optional dependency (requirements-speech.txt).
        return vosk, "Vosk offline"

    def initialize(self):
        if not self.model_path:
            return {"success": False, "error": "Offline speech model path is not configured."}
        try:
            backend, name = self._load_backend()
            self.model = backend.Model(str(self.model_path))
            self._backend = backend
            self.backend = name
            self.backend_available = True
            self.initialized = True
            self.logger.info("Offline speech recognition initialized.")
            return {"success": True, "message": "Offline speech recognition initialized."}
        except ImportError:
            return {"success": False, "error": "Optional Vosk speech package is not installed."}
        except Exception:
            # Avoid surfacing local paths or backend exception contents.
            self.logger.warning("Offline speech model initialization failed.")
            return {"success": False, "error": "Offline speech model could not be initialized."}

    def shutdown(self):
        self.model = None
        self.initialized = False
        self.backend_available = False
        return {"success": True}

    # ==========================================
    # TRANSCRIPTION
    # ==========================================

    @classmethod
    def read_wav(cls, audio):
        """Validate WAV bytes; return (pcm_bytes, sample_rate, duration).

        Raises ValueError with a user-safe message when the audio is unusable.
        """
        if not isinstance(audio, (bytes, bytearray, memoryview)):
            raise ValueError("Audio must be WAV bytes.")
        audio = bytes(audio)
        if not audio or len(audio) > cls.MAX_AUDIO_BYTES:
            raise ValueError("Audio must be between 1 byte and 4 MB.")
        try:
            with wave.open(io.BytesIO(audio), "rb") as wav:
                channels = wav.getnchannels()
                width = wav.getsampwidth()
                rate = wav.getframerate()
                frames = wav.getnframes()
                if wav.getcomptype() != "NONE" or channels != 1 or width != 2:
                    raise ValueError("WAV must be uncompressed mono PCM16.")
                if not 8000 <= rate <= 48000:
                    raise ValueError("WAV sample rate is outside the supported range.")
                duration = frames / rate
                if frames <= 0 or duration > cls.MAX_DURATION_SECONDS:
                    raise ValueError("WAV duration is empty or exceeds the limit.")
                pcm = wav.readframes(frames)
        except (wave.Error, EOFError):
            raise ValueError("Audio is not a readable WAV file.")
        if len(pcm) != frames * 2:
            raise ValueError("WAV data is incomplete.")
        return pcm, rate, duration

    def transcribe_wav(self, audio):
        """Return a validated transcript, without storing or logging audio/text."""
        if not self.initialized or self.model is None:
            return {"success": False, "error": "Offline speech recognition is unavailable."}
        self._stats["requests"] += 1
        try:
            pcm, rate, duration = self.read_wav(audio)
        except ValueError as exc:
            self._stats["errors"] += 1
            return {"success": False, "error": str(exc)}

        started = time.perf_counter()
        try:
            recognizer = self._backend.KaldiRecognizer(self.model, rate)
            recognizer.SetWords(True)
            chunk_bytes = self.CHUNK_FRAMES * 2
            for start in range(0, len(pcm), chunk_bytes):
                recognizer.AcceptWaveform(pcm[start:start + chunk_bytes])
            parsed = json.loads(recognizer.FinalResult())
            transcript = parsed.get("text") if isinstance(parsed, dict) else None
            if not isinstance(transcript, str):
                raise ValueError("Recognizer returned an invalid result.")
        except Exception:
            self._stats["errors"] += 1
            self.logger.warning("Offline speech transcription failed.")
            return {"success": False, "error": "Offline speech transcription failed."}

        processing = time.perf_counter() - started
        self._stats["audio_seconds"] += duration
        self._stats["processing_seconds"] += processing
        transcript = " ".join(transcript.split())
        words = parsed.get("result", [])
        confidences = [
            float(word["conf"]) for word in words if isinstance(words, list)
            and isinstance(word, dict)
            and isinstance(word.get("conf"), (int, float))
            and not isinstance(word.get("conf"), bool)
            and math.isfinite(word["conf"])
        ] if isinstance(words, list) else []
        confidence = round(sum(confidences) / len(confidences), 3) if confidences else None

        if not transcript:
            status = self.STATUS_NO_SPEECH
            self._stats["no_speech"] += 1
        elif confidence is not None and confidence < self.min_confidence:
            status = self.STATUS_LOW_CONFIDENCE
            self._stats["low_confidence"] += 1
        else:
            status = self.STATUS_TRANSCRIBED
            self._stats["transcribed"] += 1

        self.logger.info(
            "Offline audio transcribed. Duration: %.2f s; processing: %.3f s; status: %s.",
            duration, processing, status,
        )
        return {
            "success": True,
            "transcript": transcript,
            "duration_seconds": round(duration, 3),
            "processing_seconds": round(processing, 3),
            "confidence": confidence,
            "recognition_status": status,
        }

    # ==========================================
    # STATUS
    # ==========================================

    def get_status(self):
        stats = dict(self._stats)
        audio = stats.pop("audio_seconds")
        processing = stats.pop("processing_seconds")
        stats["real_time_factor"] = round(processing / audio, 3) if audio else None
        return {
            "module": "SpeechToTextService",
            "initialized": self.initialized,
            "backend": self.backend,
            "model_configured": bool(self.model_path),
            "min_confidence": self.min_confidence,
            "audio_retained": False,
            "statistics": stats,
        }
