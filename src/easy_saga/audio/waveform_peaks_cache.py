"""The waveform peaks of an audio file, saved once computed: opening a project does not decode its rushes again.

Computing the peaks (and the saturations) reads the whole file: seconds for a long rush. They are saved in a cache
folder (one `.npz` per file), named after the file's path and checked against its size and modification time: a
file changed since is read again. Other saturation rules (configuration) have their own cache file. A cache file that
cannot be read is ignored (and written again).
"""

import hashlib
import logging
from pathlib import Path

import numpy

from easy_saga.audio.saturation_detection import Saturation
from easy_saga.audio.waveform_peaks import ProgressCallback, WaveformPeaks, compute_waveform_peaks
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.rules_signature import sign_rules
from easy_saga.core.common.file_writing import write_file_atomically

_logger = logging.getLogger(__name__)
_CACHE_VERSION = 1  # another way of computing the peaks: every file is read again


def get_waveform_peaks(
    audio_path: Path, cache_folder: Path, report_progress: ProgressCallback | None = None
) -> WaveformPeaks:
    """The file's peaks: from the cache when the file did not change, else computed and saved."""
    cached_peaks = load_cached_peaks(audio_path, cache_folder)
    if cached_peaks is not None:
        return cached_peaks
    waveform_peaks = compute_waveform_peaks(audio_path, report_progress)
    save_cached_peaks(audio_path, cache_folder, waveform_peaks)
    return waveform_peaks


def load_cached_peaks(audio_path: Path, cache_folder: Path) -> WaveformPeaks | None:
    """The saved peaks of this very file (same size and modification time), else None."""
    cache_path = _get_cache_path(audio_path, cache_folder)
    if not cache_path.is_file():
        return None
    try:
        with numpy.load(cache_path) as cached:
            if tuple(cached["file_identity"]) != _get_file_identity(audio_path):
                return None
            return WaveformPeaks(
                minimums=cached["minimums"],
                maximums=cached["maximums"],
                samples_per_peak=int(cached["samples_per_peak"]),
                sample_rate=int(cached["sample_rate"]),
                saturations=tuple(Saturation(float(start), float(end)) for start, end in cached["saturations"]),
                saturated_peaks=cached["saturated_peaks"],
            )
    except (OSError, KeyError, ValueError) as error:
        _logger.warning("Unreadable waveform cache %s: %s", cache_path, error)
        return None


def save_cached_peaks(audio_path: Path, cache_folder: Path, waveform_peaks: WaveformPeaks) -> None:
    """Save the peaks of this file (a failure only means they are computed again next time)."""
    try:
        saturations = [(saturation.start_seconds, saturation.end_seconds) for saturation in waveform_peaks.saturations]
        file_identity = _get_file_identity(audio_path)
        write_file_atomically(
            _get_cache_path(audio_path, cache_folder),
            lambda cache_file: numpy.savez(
                cache_file,
                file_identity=numpy.array(file_identity, dtype=numpy.float64),
                minimums=waveform_peaks.minimums,
                maximums=waveform_peaks.maximums,
                samples_per_peak=waveform_peaks.samples_per_peak,
                sample_rate=waveform_peaks.sample_rate,
                saturations=numpy.array(saturations, dtype=numpy.float64).reshape(-1, 2),
                saturated_peaks=waveform_peaks.saturated_peaks,
            ),
        )
    except OSError as error:
        _logger.warning("Waveform cache not saved for %s: %s", audio_path, error)


def _get_file_identity(audio_path: Path) -> tuple[float, ...]:
    """What tells the file did not change: its size and modification time (and the cache's version)."""
    file_status = audio_path.stat()
    return float(_CACHE_VERSION), float(file_status.st_size), float(file_status.st_mtime_ns)


def _get_cache_path(audio_path: Path, cache_folder: Path) -> Path:
    saturation = get_configuration().rushes.saturation
    rules = sign_rules("saturation", (saturation.level, saturation.minimum_run_samples, saturation.merge_gap_seconds))
    path_hash = hashlib.sha1((str(audio_path.resolve()) + rules).encode("utf-8")).hexdigest()
    return cache_folder / f"{path_hash}.npz"
