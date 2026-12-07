"""When each place is heard in a montage: from the script's place lines and the dialogs placed in time.

A dialog (or a sound cue) is in the place of the last place line before it in its scene; a scene starts with no place
(`sound_cues.py` gives the sounds the same rule). A place lasts from the start of its first dialog to the start of the
next dialog in another place (or in none), so the silences between its own dialogs stay in it; the last one ends with
its last dialog. The dialogs are taken in time order: the same rule serves when generating (the slots of
`montage_plan.py`, in the script's order) and when moving the automation of a project being edited, whose clips may
have been moved (`place_automation.py`).

A project being edited may hold the user's own place automation: its windows (`PlaceWindow`) are cut out of the other
places' times (`cut_place_ranges`), so the user's automation alone decides there.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from easy_saga.core.episode.montage.script_places import PlaceLines


@dataclass(frozen=True)
class PlacedSlot:
    """A dialog (or sound cue) of the script placed in time: its line, its start and its end in seconds."""

    line_index: int
    start: float
    end: float


@dataclass(frozen=True)
class PlaceRange:
    """A time when a place is heard."""

    place_key: str
    start: float
    end: float


@dataclass(frozen=True)
class PlaceWindow:
    """A time decided by the user's automation, for one place ("": for no place, every place is cut there)."""

    place_key: str
    start: float
    end: float


def find_place_of_line(line_index: int, place_lines: PlaceLines) -> str | None:
    """The place a line of the script is in: the last place line before it in its scene, else None."""
    scene_start = max(
        (scene_line for scene_line in place_lines.scene_line_indexes if scene_line <= line_index), default=-1
    )
    place_line = max(
        (place_line for place_line in place_lines.place_keys_by_line if scene_start <= place_line < line_index),
        default=None,
    )
    return place_lines.place_keys_by_line[place_line] if place_line is not None else None


def build_place_ranges(slots: Sequence[PlacedSlot], place_lines: PlaceLines) -> list[PlaceRange]:
    """The places' times, in time order (see the module's docstring)."""
    ranges: list[PlaceRange] = []
    open_key: str | None = None
    open_start = open_end = 0.0
    for slot in sorted(slots, key=lambda placed_slot: (placed_slot.start, placed_slot.end)):
        place_key = find_place_of_line(slot.line_index, place_lines)
        if place_key == open_key and open_key is not None:
            open_end = max(open_end, slot.end)
            continue
        if open_key is not None:
            ranges.append(PlaceRange(open_key, open_start, slot.start))
        open_key, open_start, open_end = place_key, slot.start, slot.end
    if open_key is not None:
        ranges.append(PlaceRange(open_key, open_start, open_end))
    return ranges


def list_place_times(ranges: Sequence[PlaceRange], place_key: str) -> list[tuple[float, float]]:
    """The (start, end) times of one place."""
    return [(place_range.start, place_range.end) for place_range in ranges if place_range.place_key == place_key]


def cut_place_ranges(ranges: Sequence[PlaceRange], windows: Sequence[PlaceWindow]) -> list[PlaceRange]:
    """The places' times without the windows of the other places (a range may be split in two)."""
    cut_ranges = list(ranges)
    for window in windows:
        cut_ranges = [kept_range for place_range in cut_ranges for kept_range in _cut_range(place_range, window)]
    return cut_ranges


def _cut_range(place_range: PlaceRange, window: PlaceWindow) -> list[PlaceRange]:
    """The range without the window (whole when the window is its own place's): nothing, one or two parts."""
    if window.place_key and window.place_key == place_range.place_key:
        return [place_range]
    kept_ranges = []
    if place_range.start < window.start:
        kept_ranges.append(PlaceRange(place_range.place_key, place_range.start, min(place_range.end, window.start)))
    if place_range.end > window.end:
        kept_ranges.append(PlaceRange(place_range.place_key, max(place_range.start, window.end), place_range.end))
    return kept_ranges
