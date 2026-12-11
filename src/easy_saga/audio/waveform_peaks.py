"""The waveform of an audio file, reduced to a minimum and a maximum per small block of samples.

A one-hour rush has ~170 million samples per channel: drawing them is too slow, and keeping them all
costs ~700 MB. The peaks (one min/max pair per 256 samples) draw the same picture at any useful zoom,
and are read block by block, so the whole file never sits in memory. The same pass finds the saturations
(`saturation_detection.py`), so a rush is read only once.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy
import soundfile

from easy_saga.audio.saturation_detection import FrameRun, Saturation, SaturationDetector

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
        saturations: The saturated passages (clipping), merged, in order.
        saturated_peaks: True for each peak whose block holds saturated samples (what the waveform colors).
    """

    minimums: numpy.ndarray
    maximums: numpy.ndarray
    samples_per_peak: int
    sample_rate: int
    saturations: tuple[Saturation, ...] = ()
    saturated_peaks: numpy.ndarray = field(default_factory=lambda: numpy.zeros(0, dtype=bool))

    @property
    def peak_count(self) -> int:
        """The number of blocks: one minimum and one maximum each."""
        return len(self.minimums)

    def get_peak_times(self) -> numpy.ndarray:
        """Start time (seconds) of each peak's block."""
        return numpy.arange(self.peak_count) * (self.samples_per_peak / self.sample_rate)


def compute_waveform_peaks(file_path: Path, report_progress: ProgressCallback | None = None) -> WaveformPeaks:
    """Read `file_path` block by block: keep the min/max of every SAMPLES_PER_PEAK samples and find the saturations.

    Raises:
        soundfile.LibsndfileError: The file is not a readable audio file.
    """
    minimum_parts: list[numpy.ndarray] = []
    maximum_parts: list[numpy.ndarray] = []
    with soundfile.SoundFile(str(file_path)) as audio_file:
        total_frames = audio_file.frames
        saturation_detector = SaturationDetector(audio_file.samplerate)
        frames_read = 0
        for block in audio_file.blocks(blocksize=_READ_BLOCK_FRAMES, dtype="float32", always_2d=True):
            saturation_detector.add_block(block)  # before the mono mix: per channel
            block_minimums, block_maximums = _compute_block_peaks(block.mean(axis=1))
            minimum_parts.append(block_minimums)
            maximum_parts.append(block_maximums)
            frames_read += len(block)
            if report_progress is not None:
                report_progress(frames_read, total_frames)
        sample_rate = audio_file.samplerate
    saturation_detector.finish()
    minimums = _join_parts(minimum_parts)
    return WaveformPeaks(
        minimums=minimums,
        maximums=_join_parts(maximum_parts),
        samples_per_peak=SAMPLES_PER_PEAK,
        sample_rate=sample_rate,
        saturations=saturation_detector.get_saturations(),
        saturated_peaks=_build_saturated_peak_mask(saturation_detector.get_saturated_runs(), len(minimums)),
    )


def _compute_block_peaks(mono_samples: numpy.ndarray) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Min and max of every SAMPLES_PER_PEAK samples (the shorter last group is padded with its own last value)."""
    group_count = -(-len(mono_samples) // SAMPLES_PER_PEAK)  # rounded up
    padding = group_count * SAMPLES_PER_PEAK - len(mono_samples)
    padded_samples = numpy.pad(mono_samples, (0, padding), mode="edge") if padding else mono_samples
    groups = padded_samples.reshape(group_count, SAMPLES_PER_PEAK)
    return groups.min(axis=1), groups.max(axis=1)


def _build_saturated_peak_mask(saturated_runs: list[FrameRun], peak_count: int) -> numpy.ndarray:
    """True for each peak whose block of SAMPLES_PER_PEAK samples holds part of a saturated run."""
    saturated_peaks = numpy.zeros(peak_count, dtype=bool)
    for run_start, run_end in saturated_runs:
        saturated_peaks[run_start // SAMPLES_PER_PEAK : (run_end - 1) // SAMPLES_PER_PEAK + 1] = True
    return saturated_peaks


def _join_parts(parts: list[numpy.ndarray]) -> numpy.ndarray:
    return numpy.concatenate(parts) if parts else numpy.zeros(0, dtype="float32")
