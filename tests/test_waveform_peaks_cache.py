"""A rush's waveform is saved once computed: the next opening does not decode the file again."""

import os

import numpy
import soundfile

from easy_saga.audio import waveform_peaks_cache
from easy_saga.audio.waveform_peaks import compute_waveform_peaks
from easy_saga.audio.waveform_peaks_cache import get_waveform_peaks


def _write_rush(path, amplitude):
    samples = numpy.full(16000, amplitude, dtype="float32")
    samples[:100] = 1.0  # a saturation at the start
    soundfile.write(str(path), samples, 16000)


def test_the_second_reading_uses_the_saved_peaks_and_a_changed_file_is_read_again(tmp_path, monkeypatch):
    rush_path, cache_folder = tmp_path / "take.wav", tmp_path / "cache"
    _write_rush(rush_path, 0.25)
    first_peaks = get_waveform_peaks(rush_path, cache_folder)
    computed = []
    monkeypatch.setattr(
        waveform_peaks_cache,
        "compute_waveform_peaks",
        lambda path, report_progress=None: computed.append(path) or compute_waveform_peaks(path, report_progress),
    )

    cached_peaks = get_waveform_peaks(rush_path, cache_folder)
    assert computed == []  # not decoded again
    assert numpy.array_equal(cached_peaks.maximums, first_peaks.maximums)
    assert cached_peaks.saturations == first_peaks.saturations and cached_peaks.saturations
    assert cached_peaks.sample_rate == 16000

    _write_rush(rush_path, 0.5)
    os.utime(rush_path, ns=(1, 2))  # another modification time
    changed_peaks = get_waveform_peaks(rush_path, cache_folder)
    assert computed == [rush_path] and changed_peaks.minimums.max() == 0.5  # the new file's peaks


def test_an_unreadable_cache_file_is_ignored(tmp_path):
    rush_path, cache_folder = tmp_path / "take.wav", tmp_path / "cache"
    _write_rush(rush_path, 0.25)
    get_waveform_peaks(rush_path, cache_folder)
    next(cache_folder.glob("*.npz")).write_bytes(b"not a cache")
    assert get_waveform_peaks(rush_path, cache_folder).peak_count > 0
