"""Local energy-based voice activity detection for PCM16 audio buffers."""

import math
import struct
import io
import wave

from monitoring.logger import setup_logger


class VoiceActivityDetector:
    """Find speech-like energy intervals in caller-supplied PCM16 audio.

    This detector does not access a microphone, retain audio, or transcribe
    speech. Its threshold is a configurable signal level, not a semantic or
    speaker classifier.
    """

    MAX_AUDIO_SECONDS = 120
    MAX_WAV_BYTES = 4_000_000

    def __init__(
        self,
        threshold=500,
        frame_duration_ms=30,
        min_speech_frames=3,
        end_silence_frames=10,
    ):
        self.logger = setup_logger("AIstyCARE.VoiceActivityDetector")
        if (
            not isinstance(threshold, (int, float))
            or isinstance(threshold, bool)
            or not math.isfinite(threshold)
            or threshold <= 0
        ):
            raise ValueError("threshold must be a finite, positive number.")
        if not isinstance(frame_duration_ms, int) or isinstance(frame_duration_ms, bool) or frame_duration_ms < 10 or frame_duration_ms > 100:
            raise ValueError("frame_duration_ms must be an integer from 10 to 100.")
        if not isinstance(min_speech_frames, int) or isinstance(min_speech_frames, bool) or min_speech_frames < 1:
            raise ValueError("min_speech_frames must be a positive integer.")
        if not isinstance(end_silence_frames, int) or isinstance(end_silence_frames, bool) or end_silence_frames < 0:
            raise ValueError("end_silence_frames must be a non-negative integer.")
        self.threshold = float(threshold)
        self.frame_duration_ms = frame_duration_ms
        self.min_speech_frames = min_speech_frames
        self.end_silence_frames = end_silence_frames

    def analyze_pcm16(self, audio, sample_rate=16000, channels=1):
        """Return speech-like intervals for little-endian signed PCM16 bytes."""
        try:
            if not isinstance(audio, (bytes, bytearray, memoryview)):
                raise TypeError("audio must be a PCM16 bytes-like object.")
            audio = bytes(audio)
            if not isinstance(sample_rate, int) or isinstance(sample_rate, bool) or not 8000 <= sample_rate <= 48000:
                raise ValueError("sample_rate must be an integer from 8000 to 48000 Hz.")
            if not isinstance(channels, int) or isinstance(channels, bool) or channels not in (1, 2):
                raise ValueError("channels must be 1 or 2.")
            if not audio or len(audio) % (2 * channels):
                raise ValueError("audio must contain complete, non-empty PCM16 frames.")

            sample_count = len(audio) // 2
            duration_seconds = sample_count / (sample_rate * channels)
            if duration_seconds > self.MAX_AUDIO_SECONDS:
                raise ValueError("audio exceeds the 120-second analysis limit.")

            frame_samples_per_channel = max(
                1,
                round(sample_rate * self.frame_duration_ms / 1000)
            )
            frame_sample_count = frame_samples_per_channel * channels
            frame_levels = []
            frame_byte_count = frame_sample_count * 2
            for start in range(0, len(audio), frame_byte_count):
                frame_bytes = audio[start:start + frame_byte_count]
                if not frame_bytes:
                    continue
                frame = tuple(
                    sample[0]
                    for sample in struct.iter_unpack("<h", frame_bytes)
                )
                rms = math.sqrt(sum(sample * sample for sample in frame) / len(frame))
                frame_levels.append(rms)

            segments = []
            active_start = None
            active_frame_count = 0
            silence_count = 0
            last_speech_frame = None

            def finish_segment():
                if active_start is None or active_frame_count < self.min_speech_frames:
                    return
                end_frame = last_speech_frame + 1
                segments.append({
                    "start_seconds": round(active_start * self.frame_duration_ms / 1000, 3),
                    "end_seconds": round(min(end_frame * self.frame_duration_ms / 1000, duration_seconds), 3),
                    "speech_frames": active_frame_count,
                })

            for frame_index, level in enumerate(frame_levels):
                if level >= self.threshold:
                    if active_start is None:
                        active_start = frame_index
                        active_frame_count = 0
                    active_frame_count += 1
                    silence_count = 0
                    last_speech_frame = frame_index
                elif active_start is not None:
                    silence_count += 1
                    if silence_count > self.end_silence_frames:
                        finish_segment()
                        active_start = None
                        active_frame_count = 0
                        silence_count = 0
                        last_speech_frame = None

            finish_segment()
            speech_frame_count = sum(segment["speech_frames"] for segment in segments)
            self.logger.info(
                "PCM voice activity analyzed. Duration: %.2f seconds; intervals: %s.",
                duration_seconds,
                len(segments)
            )
            return {
                "success": True,
                "sample_rate": sample_rate,
                "channels": channels,
                "duration_seconds": round(duration_seconds, 3),
                "frame_count": len(frame_levels),
                "speech_frame_count": speech_frame_count,
                "threshold": self.threshold,
                "segments": segments,
            }
        except Exception as exc:
            self.logger.warning("PCM voice activity analysis failed: %s", exc)
            return {"success": False, "error": str(exc), "segments": []}

    def analyze_wav(self, audio):
        """Validate caller-supplied PCM16 WAV and return energy segments only."""
        if not isinstance(audio, (bytes, bytearray, memoryview)):
            return {"success": False, "error": "Audio must be WAV bytes.", "segments": []}
        audio = bytes(audio)
        if not audio or len(audio) > self.MAX_WAV_BYTES:
            return {"success": False, "error": "WAV audio must be between 1 byte and 4 MB.", "segments": []}
        try:
            with wave.open(io.BytesIO(audio), "rb") as wav:
                channels = wav.getnchannels()
                width = wav.getsampwidth()
                sample_rate = wav.getframerate()
                frames = wav.getnframes()
                if wav.getcomptype() != "NONE" or width != 2:
                    raise ValueError("WAV must be uncompressed PCM16 audio.")
                if channels not in (1, 2):
                    raise ValueError("WAV must be mono or stereo audio.")
                if not 8000 <= sample_rate <= 48000:
                    raise ValueError("WAV sample rate is outside the supported range.")
                duration = frames / sample_rate if sample_rate else 0
                if frames <= 0 or duration > self.MAX_AUDIO_SECONDS:
                    raise ValueError("WAV duration is empty or exceeds the 120-second limit.")
                pcm = wav.readframes(frames)
                if len(pcm) != frames * channels * width:
                    raise ValueError("WAV data is incomplete.")
            result = self.analyze_pcm16(pcm, sample_rate=sample_rate, channels=channels)
            result["audio_retained"] = False
            return result
        except (ValueError, wave.Error, EOFError) as exc:
            return {"success": False, "error": str(exc), "segments": []}
        except Exception:
            self.logger.warning("WAV voice activity analysis failed.")
            return {"success": False, "error": "WAV voice activity analysis failed.", "segments": []}

    def get_status(self):
        return {
            "module": "VoiceActivityDetector",
            "initialized": True,
            "threshold": self.threshold,
            "frame_duration_ms": self.frame_duration_ms,
        }
