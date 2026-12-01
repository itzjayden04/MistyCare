"""Offline WAV transcription through an optional Vosk model."""

import json
import math
import time
import wave

from monitoring.logger import setup_logger


class SpeechToTextService:
    """Transcribe caller-supplied WAV bytes without persisting audio.

    Vosk and a compatible local model are optional runtime dependencies. The
    service intentionally does not open microphones or contact cloud APIs.
    """

    MAX_AUDIO_BYTES = 4_000_000
    MAX_DURATION_SECONDS = 120

    def __init__(self, model_path=None):
        self.logger = setup_logger("MistyCare.SpeechToText")
        self.model_path = model_path
        self.model = None
        self.backend_available = False
        self.initialized = False

    def initialize(self):
        if not self.model_path:
            return {"success": False, "error": "Offline speech model path is not configured."}
        try:
            try:
                from utterpy import Model
                backend = "utterpy offline"
            except ImportError:
                from vosk import Model
                backend = "Vosk offline"

            self.model = Model(str(self.model_path))
            self.backend = backend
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

    def transcribe_wav(self, audio):
        """Return validated transcript, without storing or logging audio/text."""
        if not self.initialized or self.model is None:
            return {"success": False, "error": "Offline speech recognition is unavailable."}
        if not isinstance(audio, (bytes, bytearray, memoryview)):
            return {"success": False, "error": "Audio must be WAV bytes."}
        audio = bytes(audio)
        if not audio or len(audio) > self.MAX_AUDIO_BYTES:
            return {"success": False, "error": "Audio must be between 1 byte and 4 MB."}

        try:
            import io
            try:
                from utterpy import KaldiRecognizer
            except ImportError:
                from vosk import KaldiRecognizer

            with wave.open(io.BytesIO(audio), "rb") as wav:
                channels = wav.getnchannels()
                width = wav.getsampwidth()
                rate = wav.getframerate()
                frames = wav.getnframes()
                if wav.getcomptype() != "NONE" or channels != 1 or width != 2:
                    raise ValueError("WAV must be uncompressed mono PCM16.")
                if not 8000 <= rate <= 48000:
                    raise ValueError("WAV sample rate is outside the supported range.")
                duration = frames / rate if rate else 0
                if frames <= 0 or duration > self.MAX_DURATION_SECONDS:
                    raise ValueError("WAV duration is empty or exceeds the limit.")

                recognizer = KaldiRecognizer(self.model, rate)
                recognizer.SetWords(True)
                started = time.perf_counter()
                while True:
                    chunk = wav.readframes(8000)
                    if not chunk:
                        break
                    recognizer.AcceptWaveform(chunk)
                raw = recognizer.FinalResult()
            parsed = json.loads(raw)
            transcript = parsed.get("text") if isinstance(parsed, dict) else None
            if not isinstance(transcript, str):
                raise ValueError("Recognizer returned an invalid result.")
            transcript = " ".join(transcript.split())
            if not transcript:
                return {
                    "success": True,
                    "transcript": "",
                    "duration_seconds": round(duration, 3),
                    "confidence": None,
                    "recognition_status": "NO_SPEECH_RECOGNIZED",
                }
            words = parsed.get("result", [])
            confidences = [
                word["conf"] for word in words
                if isinstance(word, dict)
                and isinstance(word.get("conf"), (int, float))
                and math.isfinite(word["conf"])
            ]
            self.logger.info(
                "Offline audio transcribed. Duration: %.2f seconds; latency: %.3f seconds.",
                duration,
                time.perf_counter() - started,
            )
            return {
                "success": True,
                "transcript": transcript,
                "duration_seconds": round(duration, 3),
                "confidence": round(sum(confidences) / len(confidences), 3) if confidences else None,
                "recognition_status": "TRANSCRIBED",
            }
        except (ValueError, wave.Error, EOFError, json.JSONDecodeError) as exc:
            return {"success": False, "error": str(exc)}
        except Exception:
            self.logger.warning("Offline speech transcription failed.")
            return {"success": False, "error": "Offline speech transcription failed."}

    def get_status(self):
        return {
            "module": "SpeechToTextService",
            "initialized": self.initialized,
            "backend": getattr(self, "backend", "Unavailable"),
            "model_configured": bool(self.model_path),
            "audio_retained": False,
        }

    def shutdown(self):
        self.model = None
        self.initialized = False
        self.backend_available = False
        return {"success": True}
