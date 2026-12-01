"""Convert robot recordings to the mono PCM16 WAV the recognizer needs (8.4/8.6)."""

import array
import io
import struct
import sys
import wave


def to_mono_pcm16(data):
    """Accept PCM 16/24/32-bit or 32-bit float WAV bytes, any channel count."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("Recording is not a WAV file.")
    position, fmt, frames = 12, None, None
    while position + 8 <= len(data):
        chunk, size = data[position:position + 4], struct.unpack_from("<I", data, position + 4)[0]
        body = data[position + 8:position + 8 + size]
        if chunk == b"fmt " and len(body) >= 16:
            tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", body)
            if tag == 0xFFFE and len(body) >= 26:  # extensible: real format is in the sub-type
                tag = struct.unpack_from("<H", body, 24)[0]
            fmt = (tag, channels, rate, bits)
        elif chunk == b"data":
            frames = body
        position += 8 + size + (size % 2)
    if fmt is None or not frames:
        raise ValueError("Recording has no audio data.")
    tag, channels, rate, bits = fmt
    width = bits // 8
    if channels < 1 or (tag, bits) not in {(1, 16), (1, 24), (1, 32), (3, 32)}:
        raise ValueError(f"Unsupported recording format (type {tag}, {bits}-bit).")
    frames = frames[: len(frames) - len(frames) % (width * channels)]

    if tag == 3:
        values = array.array("f", frames)
        samples = [int(max(-1.0, min(1.0, v)) * 32767) for v in values]
    elif bits == 16:
        samples = array.array("h", frames)
    else:  # keep the two most significant bytes of each sample
        samples = array.array("h", b"".join(
            frames[i + width - 2:i + width] for i in range(0, len(frames), width)))

    mono = array.array("h", (
        sum(samples[i:i + channels]) // channels for i in range(0, len(samples), channels)))
    if sys.byteorder == "big":
        mono.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(mono.tobytes())
    return output.getvalue()
