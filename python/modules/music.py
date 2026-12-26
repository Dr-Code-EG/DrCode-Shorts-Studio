"""Generated music bed + soft pop effects (no copyrighted audio).

Synthesizes a calm chord-pad loop with the standard library only, so
the tool needs no music downloads and no extra dependencies. The loop
is cached in the temp dir and mixed low under the voice by ffmpeg.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 22050
# Am - F - C - G pad progression (frequencies in Hz), 4s per chord.
_CHORDS = [
    (220.00, 261.63, 329.63),   # Am
    (174.61, 220.00, 261.63),   # F
    (130.81, 196.00, 261.63),   # C
    (196.00, 246.94, 293.66),   # G
]
_CHORD_SECONDS = 4.0


def music_bed_path(temp_dir: Path) -> Path:
    """Return a cached 16-second ambient pad loop (WAV)."""
    out = temp_dir / "music_bed.wav"
    if out.exists() and out.stat().st_size > 100_000:
        return out
    total = int(SAMPLE_RATE * _CHORD_SECONDS * len(_CHORDS))
    frames = bytearray()
    for n in range(total):
        t = n / SAMPLE_RATE
        chord_idx = int(t // _CHORD_SECONDS) % len(_CHORDS)
        local = t - chord_idx * _CHORD_SECONDS
        # slow attack/release inside each chord so changes feel soft
        env = min(1.0, local / 1.2) * min(1.0, (_CHORD_SECONDS - local) / 1.2)
        sample = 0.0
        for freq in _CHORDS[chord_idx]:
            sample += math.sin(2 * math.pi * freq * t)
            sample += 0.35 * math.sin(2 * math.pi * freq * 2 * t)
            sample += 0.12 * math.sin(2 * math.pi * freq * 3 * t)
        # gentle overall breathing so the loop point is inaudible
        sample *= 0.16 * env * (0.85 + 0.15 * math.sin(2 * math.pi * t / 16.0))
        value = int(max(-1.0, min(1.0, sample)) * 32767)
        frames += struct.pack("<h", value)
    with wave.open(str(out), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    return out


def pop_path(temp_dir: Path) -> Path:
    """Return a cached short soft 'pop' effect (WAV, ~0.18s)."""
    out = temp_dir / "pop.wav"
    if out.exists() and out.stat().st_size > 1000:
        return out
    total = int(SAMPLE_RATE * 0.18)
    frames = bytearray()
    for n in range(total):
        t = n / SAMPLE_RATE
        freq = 620.0 - 260.0 * (t / 0.18)  # pitch drops like a bubble pop
        env = math.exp(-t * 26.0)
        value = int(math.sin(2 * math.pi * freq * t) * env * 0.5 * 32767)
        frames += struct.pack("<h", value)
    with wave.open(str(out), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    return out
