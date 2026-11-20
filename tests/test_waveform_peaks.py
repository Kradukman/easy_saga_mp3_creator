"""The min/max peaks of an audio file, read block by block."""

import numpy
import pytest
import soundfile

from easy_saga.audio.waveform_peaks import SAMPLES_PER_PEAK, compute_waveform_peaks


def _write_wav(audio_path, samples, sample_rate=8000):
    soundfile.write(str(audio_path), samples, sample_rate, subtype="FLOAT")


def test_one_peak_per_block_with_its_min_and_max(tmp_path):
    audio_path = tmp_path / "take.wav"
    samples = numpy.zeros(SAMPLES_PER_PEAK * 3, dtype="float32")
    samples[10] = 0.5
    samples[SAMPLES_PER_PEAK + 20] = -0.25
    _write_wav(audio_path, samples)

    peaks = compute_waveform_peaks(audio_path)

    assert peaks.peak_count == 3
    assert peaks.maximums[0] == pytest.approx(0.5)
    assert peaks.minimums[1] == pytest.approx(-0.25)
    assert peaks.maximums[2] == 0 and peaks.minimums[2] == 0
    assert peaks.get_peak_times()[1] == pytest.approx(SAMPLES_PER_PEAK / 8000)


def test_last_short_block_and_stereo_mixed_to_mono(tmp_path):
    audio_path = tmp_path / "take.wav"
    stereo_samples = numpy.zeros((SAMPLES_PER_PEAK + 5, 2), dtype="float32")
    stereo_samples[-1] = (0.8, 0.4)
    _write_wav(audio_path, stereo_samples)

    peaks = compute_waveform_peaks(audio_path)

    assert peaks.peak_count == 2
    assert peaks.maximums[1] == pytest.approx(0.6)


def test_long_file_reports_progress_up_to_the_end(tmp_path):
    audio_path = tmp_path / "long.flac"
    frame_count = SAMPLES_PER_PEAK * 4096 * 2 + 100  # more than two read blocks
    soundfile.write(str(audio_path), numpy.zeros(frame_count, dtype="float32"), 8000)
    progress_reports = []

    peaks = compute_waveform_peaks(audio_path, lambda done, total: progress_reports.append((done, total)))

    assert len(progress_reports) == 3
    assert progress_reports[-1] == (frame_count, frame_count)
    assert peaks.peak_count == -(-frame_count // SAMPLES_PER_PEAK)


def test_empty_file_has_no_peaks(tmp_path):
    audio_path = tmp_path / "empty.wav"
    _write_wav(audio_path, numpy.zeros(0, dtype="float32"))
    assert compute_waveform_peaks(audio_path).peak_count == 0
