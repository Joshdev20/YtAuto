"""Audio: procedurally generated background music, narration timeline and mix.

The music is synthesised from scratch, so there is no licensing question at all.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .logging_utils import get_logger

log = get_logger("ytauto.audio")

SR = 44100


def _adsr(n: int, attack: float, release: float, sr: int = SR) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a = min(n, max(1, int(attack * sr)))
    r = min(n, max(1, int(release * sr)))
    env[:a] = np.linspace(0, 1, a, dtype=np.float32)
    env[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
    return env


def _note(freq: float, duration: float, sr: int = SR, detune: float = 0.0) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n, dtype=np.float32) / sr
    f = freq * (1 + detune)
    wave = (
        np.sin(2 * np.pi * f * t)
        + 0.32 * np.sin(4 * np.pi * f * t)
        + 0.12 * np.sin(6 * np.pi * f * t)
    )
    return (wave * _adsr(n, 0.08, 0.5)).astype(np.float32)


def _fit(signal: np.ndarray, length: int) -> np.ndarray:
    """Trim or pad to exactly `length` samples.

    `_note` rounds its own length, so a caller sizing a buffer from a float
    duration can end up one sample short; adding a shorter array into a longer
    buffer would raise instead of leaving a tiny gap.
    """
    if signal.shape[0] == length:
        return signal
    if signal.shape[0] > length:
        return signal[:length]
    return np.pad(signal, (0, length - signal.shape[0]))


def _lowpass(signal: np.ndarray, window: int = 48) -> np.ndarray:
    kernel = np.hanning(window).astype(np.float32)
    kernel /= kernel.sum()
    return np.convolve(signal, kernel, mode="same").astype(np.float32)


CHORDS = [
    (110.00, 164.81, 220.00, 261.63),  # A minor
    (87.31, 130.81, 174.61, 220.00),   # F major
    (130.81, 164.81, 196.00, 261.63),  # C major
    (98.00, 146.83, 196.00, 246.94),   # G major
]


def generate_music(duration: float, seed: int = 7) -> np.ndarray:
    """Minimal dark ambient bed: slow pads, sparse arpeggio, soft pulse."""
    rng = np.random.default_rng(seed)
    total = int((duration + 2.0) * SR)
    left = np.zeros(total, dtype=np.float32)
    right = np.zeros(total, dtype=np.float32)

    bar = 8.0
    bars = int(math.ceil(duration / bar)) + 1
    for index in range(bars):
        chord = CHORDS[index % len(CHORDS)]
        start = int(index * bar * SR)
        if start >= total:
            break
        length = min(int((bar + 2.0) * SR), total - start)
        pad = np.zeros(length, dtype=np.float32)
        for freq in chord:
            pad += _fit(_note(freq, length / SR), length)
        pad /= len(chord)
        pad = _lowpass(pad, 64) * 0.5
        env = np.ones(length, dtype=np.float32)
        fade = min(int(2.0 * SR), length // 2)
        env[:fade] = np.linspace(0, 1, fade, dtype=np.float32)
        env[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        pad *= env
        left[start : start + length] += pad
        right[start : start + length] += np.roll(pad, int(0.012 * SR)) * 0.9

        # Sparse arpeggio, eighth notes.
        step = 0.5
        for note_index in range(int(bar / step)):
            if rng.random() > 0.55:
                continue
            freq = chord[note_index % len(chord)] * 2
            note_start = start + int(note_index * step * SR)
            note_len = int(0.6 * SR)
            if note_start + note_len >= total:
                break
            tone = _fit(_note(freq, 0.6) * 0.13, note_len)
            pan = 0.5 + 0.5 * math.sin(note_index)
            left[note_start : note_start + note_len] += tone * (1 - pan)
            right[note_start : note_start + note_len] += tone * pan

    # Soft sub pulse every two beats keeps the edit moving without a drum kit.
    beat = 60.0 / 88.0
    pulses = int(duration / (beat * 2))
    for index in range(pulses):
        start = int(index * beat * 2 * SR)
        length = int(0.45 * SR)
        if start + length >= total:
            break
        t = np.arange(length, dtype=np.float32) / SR
        tone = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 7) * 0.16
        left[start : start + length] += tone
        right[start : start + length] += tone

    # Air: very quiet filtered noise.
    noise = rng.normal(0, 0.01, total).astype(np.float32)
    noise = _lowpass(noise, 220)
    left += noise
    right += noise

    peak = float(max(np.abs(left).max(), np.abs(right).max(), 1e-6))
    gain = min(0.72 / peak, 8.0)
    left *= gain
    right *= gain
    return np.stack([left, right], axis=1)


def write_music(duration: float, path: Path, seed: int = 7) -> Path:
    audio = generate_music(duration, seed=seed)
    sf.write(str(path), audio, SR, subtype="PCM_16")
    return path


def build_narration_track(scene_audio: list[tuple[Path, float]], total_duration: float,
                          path: Path) -> Path:
    """Place each scene's narration on a silent timeline."""
    total = int((total_duration + 0.5) * SR)
    track = np.zeros(total, dtype=np.float32)
    for audio_path, start in scene_audio:
        if not audio_path.exists():
            continue
        data, rate = sf.read(str(audio_path), dtype="float32", always_2d=False)
        if data.ndim > 1:
            data = data.mean(axis=1)
        if rate != SR:
            # Kokoro speaks at 24 kHz; resample properly, otherwise the voice
            # plays back almost twice as fast and an octave high.
            new_len = int(round(len(data) * SR / rate))
            if new_len > 0 and len(data) > 1:
                source = np.arange(len(data), dtype=np.float64)
                target = np.linspace(0.0, len(data) - 1.0, new_len)
                data = np.interp(target, source, data).astype(np.float32)
        offset = int(start * SR)
        end = min(total, offset + len(data))
        if offset >= total:
            continue
        track[offset:end] += data[: end - offset]
    sf.write(str(path), track, SR, subtype="PCM_16")
    return path


def mix(narration: Path, music: Path | None, out_path: Path, *, music_level: float = 0.18,
        target_lufs: float = -16.0) -> Path:
    """Duck music under narration, mix and normalise loudness."""
    if music is None or not music.exists():
        filter_graph = (
            f"[0:a]highpass=f=70,acompressor=threshold=0.1:ratio=3:attack=15:release=250,"
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11[a]"
        )
        cmd = [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(narration),
            "-filter_complex", filter_graph,
            "-map", "[a]", "-ar", "48000", "-ac", "2",
            "-c:a", "pcm_s16le", str(out_path),
        ]
    else:
        filter_graph = (
            f"[1:a]volume={music_level},highpass=f=40,lowpass=f=12000[bed];"
            f"[bed][0:a]sidechaincompress=threshold=0.025:ratio=9:attack=15:release=350:makeup=1[ducked];"
            f"[0:a]highpass=f=70,acompressor=threshold=0.1:ratio=3:attack=15:release=250[voice];"
            f"[voice][ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11[a]"
        )
        cmd = [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(narration), "-i", str(music),
            "-filter_complex", filter_graph,
            "-map", "[a]", "-ar", "48000", "-ac", "2",
            "-c:a", "pcm_s16le", str(out_path),
        ]
    result = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise RuntimeError(f"audio mix failed: {result.stderr[-600:]}")
    return out_path
