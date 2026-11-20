"""The waveform of an audio file, reduced to a minimum and a maximum per small block of samples.

A one-hour rush has ~170 million samples per channel: drawing them is too slow, and keeping them all
costs ~700 MB. The peaks (one min/max pair per 256 samples) draw the same picture at any useful zoom,
and are read block by block, so the whole file never sits in memory.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy
import soundfile

SAMPLES_PER_PEAK = 256
# Samples read at once: a multiple of SAMPLES_PER_PEAK, so a block never splits a peak.
_READ_BLOCK_FRAMES = SAMPLES_PER_PEAK * 4096

ProgressCallback = Callable[[int, int], None]  # (frames read, total frames)


@dataclass(frozen=True)
class WaveformPeaks:
    """Lowest and highest sample of each block of `samples_per_peak` samples (channels mixed to mono).

    Attributes:
        minimums, maximums: One value per block, in [-1, 1].
        samples_per_peak: Samples per block (the last block may be shorter).
        sample_rate: Samples per second, to place each peak in time.
    """

    minimums: numpy.ndarray
    maximums: numpy.ndarray
    samples_per_peak: int
    sample_rate: int

    @property
    def peak_count(self) -> int:
        return len(self.minimums)

    def get_peak_times(self) -> numpy.ndarray:
        """Start time (seconds) of each peak's block."""
        return numpy.arange(self.peak_count) * (self.samples_per_peak / self.sample_rate)


def compute_waveform_peaks(file_path: Path, report_progress: ProgressCallback | None = None) -> WaveformPeaks:
    """Read `file_path` block by block and keep the min/max of every SAMPLES_PER_PEAK samples.

    Raises:
        soundfile.LibsndfileError: The file is not a readable audio file.
    """
    minimum_parts: list[numpy.ndarray] = []
    maximum_parts: list[numpy.ndarray] = []
    with soundfile.SoundFile(str(file_path)) as audio_file:
        total_frames = audio_file.frames
        frames_read = 0
        for block in audio_file.blocks(blocksize=_READ_BLOCK_FRAMES, dtype="float32", always_2d=True):
            block_minimums, block_maximums = _compute_block_peaks(block.mean(axis=1))
            minimum_parts.append(block_minimums)
            maximum_parts.append(block_maximums)
            frames_read += len(block)
            if report_progress is not None:
                report_progress(frames_read, total_frames)
        sample_rate = audio_file.samplerate
    return WaveformPeaks(
        minimums=_join_parts(minimum_parts),
        maximums=_join_parts(maximum_parts),
        samples_per_peak=SAMPLES_PER_PEAK,
        sample_rate=sample_rate,
    )


def _compute_block_peaks(mono_samples: numpy.ndarray) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Min and max of every SAMPLES_PER_PEAK samples (the shorter last group is padded with its own last value)."""
    group_count = -(-len(mono_samples) // SAMPLES_PER_PEAK)  # rounded up
    padding = group_count * SAMPLES_PER_PEAK - len(mono_samples)
    padded_samples = numpy.pad(mono_samples, (0, padding), mode="edge") if padding else mono_samples
    groups = padded_samples.reshape(group_count, SAMPLES_PER_PEAK)
    return groups.min(axis=1), groups.max(axis=1)


def _join_parts(parts: list[numpy.ndarray]) -> numpy.ndarray:
    return numpy.concatenate(parts) if parts else numpy.zeros(0, dtype="float32")
