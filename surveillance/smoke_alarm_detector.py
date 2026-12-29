# ==========================================
# AISTYCARE - SMOKE ALARM T3 AUDIO DETECTOR
# Roadmap 3.5
# ==========================================

"""Recognise the standard T3 smoke-alarm sound pattern in audio.

Smoke alarms (ISO 8201 / NFPA 72) sound a "Temporal-3" pattern: three
beeps of about 0.5 s with 0.5 s gaps, then a ~1.5 s pause, repeated.
Most residential alarms beep at roughly 3 kHz.

The detector:
1. splits PCM16 audio into 50 ms frames,
2. measures tone purity at 2.7-3.7 kHz with the Goertzel algorithm,
3. turns tone frames into beeps, and beeps into groups,
4. counts groups that match the T3 timing.

It analyses caller-supplied WAV bytes in memory and keeps nothing.
A detection is a supplementary signal: the alarm itself is authoritative.
"""

import io
import math
import struct
import wave


class SmokeAlarmT3Detector:

    FRAME_SECONDS = 0.05
    CANDIDATE_HZ = tuple(range(2700, 3800, 100))
    MIN_PURITY = 0.4          # share of frame energy in the strongest candidate tone
    MIN_RMS = 200             # ignore near-silence
    BEEP_SECONDS = (0.3, 0.8)
    GAP_SECONDS = (0.3, 0.8)
    PAUSE_SECONDS = (1.0, 2.5)
    MAX_SECONDS = 60
    MAX_BYTES = 4_000_000

    def analyze_wav(self, audio):
        try:
            samples, rate = self._read(audio)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        return self.analyze_samples(samples, rate)

    def analyze_samples(self, samples, rate):
        frame = max(1, int(rate * self.FRAME_SECONDS))
        tone_frames, purities, freqs = [], [], []
        coefficients = {hz: 2 * math.cos(2 * math.pi * hz / rate) for hz in self.CANDIDATE_HZ
                        if hz < rate / 2}
        for start in range(0, len(samples) - frame + 1, frame):
            chunk = samples[start:start + frame]
            energy = sum(s * s for s in chunk)
            rms = math.sqrt(energy / frame)
            if rms < self.MIN_RMS or energy == 0:
                tone_frames.append(False)
                continue
            best_hz, best_power = None, 0.0
            for hz, coeff in coefficients.items():
                s_prev = s_prev2 = 0.0
                for x in chunk:
                    s = x + coeff * s_prev - s_prev2
                    s_prev2, s_prev = s_prev, s
                power = s_prev2 * s_prev2 + s_prev * s_prev - coeff * s_prev * s_prev2
                if power > best_power:
                    best_hz, best_power = hz, power
            # Goertzel power of a pure tone is about energy * N / 2.
            purity = min(1.0, best_power / (energy * frame / 2)) if energy else 0.0
            is_tone = purity >= self.MIN_PURITY
            tone_frames.append(is_tone)
            if is_tone:
                purities.append(purity)
                freqs.append(best_hz)

        beeps = self._runs(tone_frames)  # [(start_s, end_s)]
        groups = self._group(beeps)
        t3_groups = [g for g in groups if self._is_t3(g)]
        detected = len(t3_groups) >= 1
        purity = sum(purities) / len(purities) if purities else 0.0
        confidence = 0.0
        if detected:
            confidence = (0.7 if len(t3_groups) == 1 else 0.9) * (0.6 + 0.4 * purity)
            confidence = round(min(confidence, 0.99), 3)
        dominant = max(set(freqs), key=freqs.count) if freqs else None
        return {
            "success": True,
            "detected": detected,
            "pattern": "T3" if detected else None,
            "confidence": confidence,
            "t3_groups": len(t3_groups),
            "beeps": len(beeps),
            "dominant_frequency_hz": dominant,
            "duration_seconds": round(len(samples) / rate, 2),
            "audio_retained": False,
            "limitation": "Supplementary signal only; the smoke alarm itself is authoritative.",
        }

    # ------------------------------------------------------------------
    def _runs(self, flags):
        runs, start = [], None
        for index, flag in enumerate(flags + [False]):
            if flag and start is None:
                start = index
            elif not flag and start is not None:
                runs.append((start * self.FRAME_SECONDS, index * self.FRAME_SECONDS))
                start = None
        return runs

    def _group(self, beeps):
        groups, current = [], []
        for beep in beeps:
            if current and beep[0] - current[-1][1] > self.GAP_SECONDS[1] + 0.1:
                groups.append(current)
                current = []
            current.append(beep)
        if current:
            groups.append(current)
        # Remember the pause that follows each group for T3 validation.
        result = []
        for index, group in enumerate(groups):
            pause = groups[index + 1][0][0] - group[-1][1] if index + 1 < len(groups) else None
            result.append({"beeps": group, "pause_after": pause})
        return result

    def _is_t3(self, group):
        beeps = group["beeps"]
        if len(beeps) != 3:
            return False
        tolerance = 0.1  # one frame of slack either side
        for start, end in beeps:
            if not self.BEEP_SECONDS[0] - tolerance <= end - start <= self.BEEP_SECONDS[1] + tolerance:
                return False
        for (_, end), (start, _) in zip(beeps, beeps[1:]):
            if not self.GAP_SECONDS[0] - tolerance <= start - end <= self.GAP_SECONDS[1] + tolerance:
                return False
        pause = group["pause_after"]
        return pause is None or self.PAUSE_SECONDS[0] - tolerance <= pause <= self.PAUSE_SECONDS[1] + tolerance

    def _read(self, audio):
        if not isinstance(audio, (bytes, bytearray, memoryview)):
            raise ValueError("Audio must be WAV bytes.")
        audio = bytes(audio)
        if not audio or len(audio) > self.MAX_BYTES:
            raise ValueError("Audio must be between 1 byte and 4 MB.")
        try:
            with wave.open(io.BytesIO(audio), "rb") as wav:
                channels, width, rate, frames = (wav.getnchannels(), wav.getsampwidth(),
                                                 wav.getframerate(), wav.getnframes())
                if wav.getcomptype() != "NONE" or width != 2 or channels not in (1, 2):
                    raise ValueError("WAV must be uncompressed mono or stereo PCM16.")
                if not 8000 <= rate <= 48000:
                    raise ValueError("WAV sample rate is outside the supported range.")
                if frames <= 0 or frames / rate > self.MAX_SECONDS:
                    raise ValueError("WAV duration is empty or exceeds 60 seconds.")
                raw = wav.readframes(frames)
        except (wave.Error, EOFError):
            raise ValueError("Audio is not a readable WAV file.")
        values = [v[0] for v in struct.iter_unpack("<h", raw[: len(raw) - len(raw) % 2])]
        if channels == 2:
            values = [(values[i] + values[i + 1]) // 2 for i in range(0, len(values) - 1, 2)]
        return values, rate
