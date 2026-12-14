"""The volume changes of a rush: passages made louder or quieter, never written into the audio file.

A rush's gain is a list of passages in time order, never overlapping, each with its gain in dB; 0 dB everywhere
else. A change adds to the gain of a span (cut at its edges), a reset brings a span back to 0 dB. The same factors
are used to draw the waveform and to play the rush.
"""

import itertools
from dataclasses import dataclass

import numpy

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import VolumeRules


@dataclass(frozen=True)
class GainPassage:
    """A passage of a rush whose volume the user changed, by `gain_db` decibels."""

    start_seconds: float
    end_seconds: float
    gain_db: float


@dataclass(frozen=True)
class RushGain:
    """The passages of a rush whose volume was changed, in time order (0 dB elsewhere)."""

    passages: tuple[GainPassage, ...] = ()

    def is_changed(self) -> bool:
        """True when the user changed the volume somewhere."""
        return bool(self.passages)


def with_gain_added(rush_gain: RushGain, start_seconds: float, end_seconds: float, delta_db: float) -> RushGain:
    """`delta_db` added to the gain between `start_seconds` and `end_seconds` (clamped to ±24 dB)."""
    if end_seconds <= start_seconds:
        return rush_gain
    pieces = _split_into_pieces(rush_gain, start_seconds, end_seconds)
    changed_pieces = [
        GainPassage(piece.start_seconds, piece.end_seconds, _clamp_db(piece.gain_db + delta_db))
        if start_seconds <= piece.start_seconds and piece.end_seconds <= end_seconds
        else piece
        for piece in pieces
    ]
    return RushGain(_merge(changed_pieces))


def with_gain_reset(rush_gain: RushGain, start_seconds: float, end_seconds: float) -> RushGain:
    """The span between `start_seconds` and `end_seconds` back to 0 dB."""
    pieces = _split_into_pieces(rush_gain, start_seconds, end_seconds)
    kept_pieces = [
        piece for piece in pieces if not (start_seconds <= piece.start_seconds and piece.end_seconds <= end_seconds)
    ]
    return RushGain(_merge(kept_pieces))


def get_gain_factors(rush_gain: RushGain, times_seconds: numpy.ndarray) -> numpy.ndarray:
    """The linear factor (1.0 at 0 dB, about 2.0 at +6 dB) at each time."""
    factors = numpy.ones(len(times_seconds), dtype=numpy.float32)
    for passage in rush_gain.passages:
        first, last = numpy.searchsorted(times_seconds, (passage.start_seconds, passage.end_seconds))
        factors[first:last] = 10 ** (passage.gain_db / 20)
    return factors


def get_gain_db_at(rush_gain: RushGain, time_seconds: float) -> float:
    """The gain in dB at one time (0 dB outside the changed passages)."""
    for passage in rush_gain.passages:
        if passage.start_seconds <= time_seconds < passage.end_seconds:
            return passage.gain_db
    return 0.0


def apply_gain_to_peaks(
    maximums: numpy.ndarray, minimums: numpy.ndarray, peak_times: numpy.ndarray, rush_gain: RushGain
) -> tuple[numpy.ndarray, numpy.ndarray, numpy.ndarray]:
    """The peaks as heard with the gain (clipped to full scale), and True where the gain makes them clip."""
    factors = get_gain_factors(rush_gain, peak_times)
    gained_maximums = maximums * factors
    gained_minimums = minimums * factors
    is_clipped = (gained_maximums > 1.0) | (gained_minimums < -1.0)
    return numpy.clip(gained_maximums, -1.0, 1.0), numpy.clip(gained_minimums, -1.0, 1.0), is_clipped


def is_gain_changed_between(rush_gain: RushGain, start_seconds: float, end_seconds: float) -> bool:
    """True when a changed passage overlaps the time range."""
    return any(
        passage.start_seconds < end_seconds and start_seconds < passage.end_seconds for passage in rush_gain.passages
    )


def _split_into_pieces(rush_gain: RushGain, start_seconds: float, end_seconds: float) -> list[GainPassage]:
    """The passages cut at `start_seconds` and `end_seconds`, plus a 0 dB piece for any gap inside the span."""
    pieces: list[GainPassage] = []
    for passage in rush_gain.passages:
        cut_times = sorted(
            {passage.start_seconds, passage.end_seconds}
            | {time for time in (start_seconds, end_seconds) if passage.start_seconds < time < passage.end_seconds}
        )
        pieces += [
            GainPassage(cut_start, cut_end, passage.gain_db) for cut_start, cut_end in itertools.pairwise(cut_times)
        ]
    covered_start = start_seconds
    for passage in sorted(rush_gain.passages, key=lambda passage: passage.start_seconds):
        if passage.end_seconds <= start_seconds or passage.start_seconds >= end_seconds:
            continue
        if passage.start_seconds > covered_start:
            pieces.append(GainPassage(covered_start, passage.start_seconds, 0.0))
        covered_start = max(covered_start, passage.end_seconds)
    if covered_start < end_seconds:
        pieces.append(GainPassage(covered_start, end_seconds, 0.0))
    return sorted(pieces, key=lambda piece: piece.start_seconds)


def _merge(pieces: list[GainPassage]) -> tuple[GainPassage, ...]:
    """Touching pieces with the same gain made one; 0 dB pieces dropped (0 dB is the default)."""
    merged: list[GainPassage] = []
    for piece in sorted(pieces, key=lambda piece: piece.start_seconds):
        if abs(piece.gain_db) < 1e-9:
            continue
        if merged and abs(merged[-1].end_seconds - piece.start_seconds) < 1e-9 and merged[-1].gain_db == piece.gain_db:
            merged[-1] = GainPassage(merged[-1].start_seconds, piece.end_seconds, piece.gain_db)
        else:
            merged.append(piece)
    return tuple(merged)


def _clamp_db(gain_db: float) -> float:
    return round(min(max(gain_db, _get_rules().lowest_gain_db), _get_rules().highest_gain_db), 2)


def _get_rules() -> VolumeRules:
    return get_configuration().rushes.volume
