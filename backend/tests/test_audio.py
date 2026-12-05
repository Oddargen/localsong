"""Audio processing utilities (waveforms, artwork, probing, conversion)."""

from __future__ import annotations

import numpy as np
import pytest

from localsong import audio


@pytest.fixture()
def tone(tmp_path):
    import soundfile as sf

    sample_rate = 32000
    duration = 2.0
    time_axis = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    signal = (0.4 * np.sin(2 * np.pi * 220 * time_axis)).astype(np.float32)
    path = tmp_path / "tone.wav"
    sf.write(str(path), signal, sample_rate, subtype="FLOAT")
    return path


def test_probe_reads_duration(tone):
    meta = audio.probe(tone)
    assert meta.sample_rate == 32000
    assert 1.9 <= meta.duration <= 2.1
    assert meta.channels == 1


def test_waveform_peaks_are_normalised(tone, tmp_path):
    peaks = audio.write_waveform(tone, tmp_path / "wave.json", buckets=64)
    assert len(peaks) == 64
    assert max(peaks) == pytest.approx(1.0, abs=0.01)
    assert all(0.0 <= value <= 1.0 for value in peaks)


def test_artwork_is_generated_locally(tmp_path):
    path = audio.artwork_for("test-seed", tmp_path / "cover.png", "Title")
    assert path.exists()
    assert path.stat().st_size > 500
    # Deterministic: the same seed produces the same cover.
    again = audio.artwork_for("test-seed", tmp_path / "cover2.png", "Title")
    assert path.read_bytes() == again.read_bytes()


def test_different_seeds_produce_different_cover(tmp_path):
    first = audio.artwork_for("seed-a", tmp_path / "a.png")
    second = audio.artwork_for("seed-b", tmp_path / "b.png")
    assert first.read_bytes() != second.read_bytes()


def test_missing_file_raises(tmp_path):
    with pytest.raises(audio.AudioError):
        audio.probe(tmp_path / "nope.wav")


@pytest.mark.skipif(not audio.ffmpeg_available(), reason="FFmpeg not installed")
def test_convert_and_trim(tone, tmp_path):
    mp3 = audio.convert(tone, tmp_path / "out.mp3", "mp3")
    assert mp3.exists() and mp3.stat().st_size > 500
    trimmed = audio.trim(tone, tmp_path / "trim.wav", 0.5, 1.2)
    assert audio.probe(trimmed).duration == pytest.approx(0.7, abs=0.1)


def test_sample_rate_conversion_in_memory(tone):
    samples, rate = audio.read_samples(tone, target_rate=16000)
    assert rate == 16000
    assert 31000 <= len(samples) <= 33000
