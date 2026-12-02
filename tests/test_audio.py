from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from ytauto.audio import SR, build_narration_track


def _tone(path: Path, seconds: float, rate: int) -> Path:
    samples = np.sin(2 * np.pi * 220 * np.arange(int(seconds * rate)) / rate).astype(np.float32) * 0.4
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), samples, rate)
    return path


def test_narration_keeps_its_duration_when_resampled(tmp_path: Path) -> None:
    """A 24 kHz narration file must not play back faster than it was spoken."""
    voice = _tone(tmp_path / "voice.wav", 4.0, 24000)
    track = build_narration_track([(voice, 0.5)], 6.0, tmp_path / "track.wav")

    data, rate = sf.read(str(track), dtype="float32")
    assert rate == SR
    indices = np.where(np.abs(data) > 0.01)[0]
    assert indices.size, "narration is missing from the track"

    spoken = (indices[-1] - indices[0]) / rate
    start = indices[0] / rate
    assert 3.6 < spoken < 4.2, f"narration compressed to {spoken:.2f}s of 4.00s"
    assert 0.4 < start < 0.7


@pytest.mark.parametrize("seconds", [8.38, 8.39, 45.0, 45.1, 106.2])
def test_music_generation_handles_rounding(seconds: float) -> None:
    """Note buffers round to whole samples, so a pad must never be one short."""
    from ytauto.audio import generate_music

    music = generate_music(seconds)
    assert music.ndim == 2 and music.shape[1] == 2, music.shape
    assert music.shape[0] >= int(seconds * SR)
    assert np.isfinite(music).all()
