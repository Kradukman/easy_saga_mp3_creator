"""Find where a recording saturates (clipping), block by block, while the file is read for its waveform.

A sample is saturated at `level` of full scale or more (decoded MP3 / OGG can even go past 1.0).
A saturation is `minimum_run_samples` saturated samples in a row on one channel: a single sample at full scale is a
legitimate peak. Each channel is checked on its own, so clipping on one side of a stereo file is not hidden by the
mono mix. Runs closer than `merge_gap_seconds` make one saturation (one clipped shout counts once).
A recording held just below full scale by a limiter is not saturated by this rule.
"""

from dataclasses import dataclass

import numpy

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import SaturationRules

FrameRun = tuple[int, int]  # (first frame, frame after the last), counted from the start of the file


@dataclass(frozen=True)
class Saturation:
    """A saturated passage of the file, in seconds (end excluded)."""

    start_seconds: float
    end_seconds: float


def find_next_saturation(saturations: tuple[Saturation, ...], position_seconds: float) -> Saturation | None:
    """The first saturation starting after `position_seconds`, else the first one (wrap); None if there are none."""
    for saturation in saturations:
        if saturation.start_seconds > position_seconds + _get_rules().next_margin_seconds:
            return saturation
    return saturations[0] if saturations else None


class SaturationDetector:
    """Fed the blocks of a file in order (frames × channels); follows the saturated runs across block boundaries."""

    def __init__(self, sample_rate: int) -> None:
        self._sample_rate = sample_rate
        self._frames_seen = 0
        # Per channel: first frame of the saturated run still open at the end of the last block, or None.
        self._open_run_starts: list[int | None] = []
        self._runs: list[FrameRun] = []

    def add_block(self, block: numpy.ndarray) -> None:
        """Look for saturated runs in the next block (shape: frames × channels)."""
        if not self._open_run_starts:
            self._open_run_starts = [None] * block.shape[1]
        saturated_samples = numpy.abs(block) >= _get_rules().level
        for channel_index in range(block.shape[1]):
            self._follow_channel_runs(channel_index, saturated_samples[:, channel_index])
        self._frames_seen += len(block)

    def finish(self) -> None:
        """The file is fully read: close the runs still open at its end."""
        for channel_index, open_run_start in enumerate(self._open_run_starts):
            if open_run_start is not None:
                self._keep_run(open_run_start, self._frames_seen)
                self._open_run_starts[channel_index] = None

    def get_saturated_runs(self) -> list[FrameRun]:
        """Every saturated run of every channel, by start frame (not merged: what the waveform colors)."""
        return sorted(self._runs)

    def get_saturations(self) -> tuple[Saturation, ...]:
        """The saturations, runs closer than `merge_gap_seconds` merged, in order."""
        merge_gap_frames = round(_get_rules().merge_gap_seconds * self._sample_rate)
        merged_runs: list[list[int]] = []
        for run_start, run_end in self.get_saturated_runs():
            if merged_runs and run_start - merged_runs[-1][1] <= merge_gap_frames:
                merged_runs[-1][1] = max(merged_runs[-1][1], run_end)
            else:
                merged_runs.append([run_start, run_end])
        return tuple(
            Saturation(run_start / self._sample_rate, run_end / self._sample_rate) for run_start, run_end in merged_runs
        )

    def _follow_channel_runs(self, channel_index: int, saturated_samples: numpy.ndarray) -> None:
        """Close the runs that end in this block; keep the one reaching its end open for the next block."""
        # +1 where a run starts, -1 just after it ends (the block is padded with unsaturated samples).
        padded_samples = numpy.concatenate(([False], saturated_samples, [False])).astype(numpy.int8)
        edges = numpy.diff(padded_samples)
        run_starts = numpy.flatnonzero(edges == 1)
        run_ends = numpy.flatnonzero(edges == -1)
        open_run_start = self._open_run_starts[channel_index]
        if open_run_start is not None and not saturated_samples[:1].any():
            self._keep_run(open_run_start, self._frames_seen)  # the open run ended with the last block
            open_run_start = None
        for run_start, run_end in zip(run_starts, run_ends, strict=True):
            continues_open_run = run_start == 0 and open_run_start is not None
            file_run_start = open_run_start if continues_open_run else self._frames_seen + int(run_start)
            open_run_start = None
            if run_end == len(saturated_samples):
                open_run_start = file_run_start  # may go on in the next block
            else:
                self._keep_run(file_run_start, self._frames_seen + int(run_end))
        self._open_run_starts[channel_index] = open_run_start

    def _keep_run(self, run_start: int, run_end: int) -> None:
        if run_end - run_start >= _get_rules().minimum_run_samples:
            self._runs.append((run_start, run_end))


def _get_rules() -> SaturationRules:
    return get_configuration().rushes.saturation
