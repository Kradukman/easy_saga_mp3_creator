"""Automation envelopes in a Reaper project: an effect's bypass, a send's volume.

Written as Reaper 7.61 saves them (the user's Tasheman08_v4, 2026-12-04):
- a bypass, in the track's `<FXCHAIN>` after its effect's `FXID`: `<PARMENV N:bypass 0 1 0.5 "Bypass / <name>"`, where
  N is the effect's number of parameters (ReaEQ 16, AULowpass 2) and a container's is 0; then `EGUID`, `ACT 1 -1`,
  `VIS 1 1 1`, `LANEHEIGHT 0 0`, `ARM 1`, `DEFSHAPE 1 -1 -1` (square) and one `PT <seconds> <value> <shape>` per point:
  0 the effect plays, 1 it is bypassed;
- a send's volume, on the receiving track after its `AUXRECV` line: `<AUXVOLENV`, the same lines, then its points, as
  an amplitude (1: 0 dB, 0: silent; no `VOLTYPE` line, which would read them as fader positions).

`replace_envelope_points` moves an envelope already in a project: its `PT` lines are replaced, every other line kept.
`write_points_in_mode` writes new points in an envelope that has some, as the user chose (`AutomationMode`): keep
them, overwrite them, or keep them in a window and put the new ones around it (`read_envelope_points`,
`find_automation_window`, `keep_points_after`).
"""

import uuid
from collections.abc import Sequence
from enum import Enum

from easy_saga.core.reaper.reaper_text import indent_of

EnvelopePoint = tuple[float, float]  # (seconds, value)

EFFECT_PLAYS = 0.0
EFFECT_BYPASSED = 1.0
SEND_HEARD = 1.0  # 0 dB
SEND_SILENT = 0.0
CONTAINER_PARAMETER_COUNT = 0  # a container has no parameter of its own: its bypass is parameter 0
_SQUARE_SHAPE = 1  # the value jumps at each point
_POINT_PREFIX = "PT "


class AutomationMode(Enum):
    """What happens to an envelope that already has points, when new ones are written."""

    KEEP = "keep"  # left as it is
    OVERWRITE = "overwrite"  # replaced by the new points
    AROUND = "around"  # kept in a window (by default its own: `find_automation_window`), the new points around it


def write_bypass_envelope(
    parameter_count: int | str, effect_name: str, points: Sequence[EnvelopePoint], indent: str, indent_step: str
) -> list[str]:
    """The `<PARMENV>` of an effect's bypass (`parameter_count`: its parameters; a container: 0; "" for none written,
    Reaper then finds the bypass by its name)."""
    header = f'PARMENV {parameter_count}:bypass 0 1 0.5 "Bypass / {effect_name}"'
    return _write_envelope(header, points, indent, indent_step)


def write_send_volume_envelope(points: Sequence[EnvelopePoint], indent: str, indent_step: str) -> list[str]:
    """The `<AUXVOLENV>` of a send, after its `AUXRECV` line (amplitudes: 1 for 0 dB, 0 silent)."""
    return _write_envelope("AUXVOLENV", points, indent, indent_step)


def build_switch_points(
    ranges: Sequence[tuple[float, float]], inside_value: float, outside_value: float
) -> tuple[EnvelopePoint, ...]:
    """Square points: `inside_value` during each (start, end) range, `outside_value` before, between and after.
    The ranges are sorted and joined when they touch."""
    joined: list[list[float]] = []
    for start, end in sorted(ranges):
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    is_inside_at_start = bool(joined) and joined[0][0] <= 0
    points: list[EnvelopePoint] = [(0.0, inside_value if is_inside_at_start else outside_value)]
    for start, end in joined:
        if start > 0:
            points.append((start, inside_value))
        points.append((end, outside_value))
    return tuple(points)


def replace_envelope_points(envelope_lines: Sequence[str], points: Sequence[EnvelopePoint]) -> list[str]:
    """An envelope chunk with new points: its `PT` lines replaced where the first one was (before its closing `>`
    when it had none), every other line kept."""
    point_indexes = [index for index, line in enumerate(envelope_lines) if _is_point(line)]
    if point_indexes:
        insert_index = point_indexes[0]
        point_indent = indent_of(envelope_lines[insert_index])
    else:
        insert_index = len(envelope_lines) - 1
        point_indent = indent_of(envelope_lines[0]) + "  "
    lines_after = [line for line in envelope_lines[insert_index:] if not _is_point(line)]
    new_point_lines = [f"{point_indent}{_write_point(point)}" for point in points]
    return [*envelope_lines[:insert_index], *new_point_lines, *lines_after]


def read_envelope_points(envelope_lines: Sequence[str]) -> list[EnvelopePoint]:
    """An envelope's points (`PT <seconds> <value> …`, the extra fields ignored)."""
    points = []
    for line in envelope_lines:
        if _is_point(line):
            words = line.split()
            points.append((float(words[1]), float(words[2])))
    return points


def read_value_at(points: Sequence[EnvelopePoint], seconds: float) -> float:
    """The value of square points (in time order) at a moment: the last point's at or before it, else the first's."""
    return next((value for point_seconds, value in reversed(points) if point_seconds <= seconds), points[0][1])


def find_automation_window(points: Sequence[EnvelopePoint]) -> tuple[float, float]:
    """When the user's automation decides: from its first point after 0 s (a point at 0 s only sets the lane's
    starting value, as Reaper adds one) to its last point."""
    later_seconds = [seconds for seconds, _value in points if seconds > 0]
    start = min(later_seconds, default=0.0)
    return start, max(seconds for seconds, _value in points)


def keep_points_after(points: Sequence[EnvelopePoint], last_seconds: float) -> tuple[EnvelopePoint, ...]:
    """The points after `last_seconds`, starting there with the value the points have at that moment."""
    value_at_last = read_value_at(points, last_seconds)
    return ((last_seconds, value_at_last), *(point for point in points if point[0] > last_seconds))


def write_points_in_mode(
    envelope_lines: Sequence[str],
    points: Sequence[EnvelopePoint],
    mode: AutomationMode,
    kept_window: tuple[float, float] | None = None,
) -> list[str]:
    """An envelope with new points, as the user chose: kept, overwritten, or kept in `kept_window` (by default the
    envelope's own: `find_automation_window`) with the new points before and after it."""
    existing_points = read_envelope_points(envelope_lines)
    if mode == AutomationMode.KEEP and existing_points:
        return list(envelope_lines)
    if mode == AutomationMode.AROUND and existing_points:
        start, end = kept_window or find_automation_window(existing_points)
        return _write_points_around(envelope_lines, points, start, end)
    return replace_envelope_points(envelope_lines, points)


def _write_points_around(
    envelope_lines: Sequence[str], points: Sequence[EnvelopePoint], start: float, end: float
) -> list[str]:
    """The envelope's point lines from `start` to `end` kept as they are (a point's shape, its selection), the new
    points before `start`, then from `end` (where the new points' value comes back)."""
    point_indexes = [index for index, line in enumerate(envelope_lines) if _is_point(line)]
    first_point_index = point_indexes[0]
    point_indent = indent_of(envelope_lines[first_point_index])
    kept_lines = [
        envelope_lines[index] for index in point_indexes if start <= _read_point_seconds(envelope_lines[index]) <= end
    ]
    points_before = [point for point in points if point[0] < start]
    new_lines_before = [f"{point_indent}{_write_point(point)}" for point in points_before]
    new_lines_after = [f"{point_indent}{_write_point(point)}" for point in keep_points_after(points, end)]
    lines_after = [line for line in envelope_lines[first_point_index:] if not _is_point(line)]
    return [
        *envelope_lines[:first_point_index],
        *new_lines_before,
        *kept_lines,
        *new_lines_after,
        *lines_after,
    ]


def _write_envelope(header: str, points: Sequence[EnvelopePoint], indent: str, indent_step: str) -> list[str]:
    inner = indent + indent_step
    return [
        f"{indent}<{header}",
        f"{inner}EGUID {{{str(uuid.uuid4()).upper()}}}",
        f"{inner}ACT 1 -1",
        f"{inner}VIS 1 1 1",
        f"{inner}LANEHEIGHT 0 0",
        f"{inner}ARM 1",
        f"{inner}DEFSHAPE {_SQUARE_SHAPE} -1 -1",
        *(f"{inner}{_write_point(point)}" for point in points),
        f"{indent}>",
    ]


def _write_point(point: EnvelopePoint) -> str:
    seconds, value = point
    return f"{_POINT_PREFIX}{seconds:.8f} {value:g} {_SQUARE_SHAPE}"


def _read_point_seconds(line: str) -> float:
    return float(line.split()[1])


def _is_point(line: str) -> bool:
    return line.lstrip().startswith(_POINT_PREFIX)
