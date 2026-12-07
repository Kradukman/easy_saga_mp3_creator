"""Edit and Mix ▸ Ongoing ▸ Move the places' automation: a project being edited gets its places' switching again.

The user moved clips in Reaper: the places no longer start where Generate put them. The heard clips are linked to the
script's dialogs again (`reaper_project_clips.list_heard_clips` → `playhead_lines.map_dialog_clips`: by the rush passage
they play, else by their name), each dialog is in its place (`place_ranges.py`), and each place's times are rebuilt in
the clips' new order. In every track:
- a container named after a place (`script_places.match_place`: "Taverne", as Generate names them, or the user's name
  holding the place's) gets its bypass points replaced (0 in the place, 1 elsewhere), or a bypass automation when it
  had none (a container's bypass is its parameter 0);
- a track holding one place's container (a track per place) gets its send's volume points replaced (heard in the
  place, silent elsewhere), when the send's volume is automated.
Every other line is kept as it was. A place of the script without a container is said (`missing_place_names`).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.core.common.file_writing import find_free_path
from easy_saga.core.episode.montage.place_ranges import PlacedSlot, PlaceRange, build_place_ranges, list_place_times
from easy_saga.core.episode.montage.reaper_fx_reading import read_container_name
from easy_saga.core.episode.montage.script_places import PlaceLines, ScriptPlace, match_place
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.script.playhead_lines import map_dialog_clips
from easy_saga.core.reaper.reaper_envelopes import (
    CONTAINER_PARAMETER_COUNT,
    AutomationMode,
    EFFECT_BYPASSED,
    EFFECT_PLAYS,
    SEND_HEARD,
    SEND_SILENT,
    EnvelopePoint,
    build_switch_points,
    read_envelope_points,
    replace_envelope_points,
    write_bypass_envelope,
    write_points_in_mode,
)
from easy_saga.core.reaper.reaper_project_clips import list_heard_clips
from easy_saga.core.reaper.reaper_project_reading import ReaperProject, ReaperTrack
from easy_saga.core.reaper.reaper_text import find_chunk_end, indent_of

_PARAMETER_ENVELOPE_OPENING = "<PARMENV"
_BYPASS_ENVELOPE_MARK = ":bypass"  # `<PARMENV 0:bypass …`: the number is the effect's parameter count
_SEND_VOLUME_OPENING = "<AUXVOLENV"
_PLUGIN_END = "WAK"  # the last line of a plugin (or container) in a chain
_INDENT_STEP = "  "
_NEW_PROJECT_SUFFIX = " places"  # "Episode 1 places.rpp": the places' automation moved into a new project


@dataclass(frozen=True)
class PlaceScript:
    """What the script says of its places: the places, where each starts, and the dialogs the clips are linked to."""

    places: tuple[ScriptPlace, ...]
    place_lines: PlaceLines
    dialog_lines: tuple[DialogLine, ...]
    transcripts: tuple[RushTranscript, ...]


@dataclass(frozen=True)
class AutomationMove:
    """The project with its places' automation moved, the places moved and those without a container."""

    project: ReaperProject
    moved_place_names: tuple[str, ...]
    missing_place_names: tuple[str, ...]


def choose_places_project_path(reaper_project_path: Path) -> Path:
    """The new project written next to the original: "<name> places.rpp" ("<name> places 2.rpp" if taken)."""
    wished_name = f"{reaper_project_path.stem}{_NEW_PROJECT_SUFFIX}{reaper_project_path.suffix}"
    return find_free_path(reaper_project_path.with_name(wished_name))


def has_place_containers(project: ReaperProject, places: Sequence[ScriptPlace]) -> bool:
    """Whether a track of the project has a container named after one of the places."""
    return any(_list_place_containers(track, places) for track in project.tracks)


def move_place_automation(
    project: ReaperProject, script: PlaceScript, project_folder: Path | None = None
) -> AutomationMove:
    """The project with each place's switching where its dialogs are now (see the module's docstring);
    `project_folder`: where the rushes named alone in the project are."""
    ranges = list_project_place_ranges(project, script, project_folder)
    moved_keys: set[str] = set()
    tracks = []
    for track in project.tracks:
        moved_track, track_keys = _move_track(track, script.places, ranges)
        tracks.append(moved_track)
        moved_keys |= track_keys
    moved_names = tuple(place.name for place in script.places if place.key in moved_keys)
    missing_names = tuple(place.name for place in script.places if place.key not in moved_keys)
    return AutomationMove(replace(project, tracks=tuple(tracks)), moved_names, missing_names)


def list_project_place_ranges(
    project: ReaperProject, script: PlaceScript, project_folder: Path | None = None
) -> list[PlaceRange]:
    """When each place is heard in the project now: its heard clips linked to their dialogs (by their rush, else
    their name), each dialog in its place."""
    return build_place_ranges(list_project_place_slots(project, script, project_folder), script.place_lines)


def list_project_place_slots(
    project: ReaperProject, script: PlaceScript, project_folder: Path | None = None
) -> list[PlacedSlot]:
    """The project's heard clips linked to their dialogs (by their rush, else their name), as the places' slots."""
    clips = list_heard_clips(project, project_folder)
    dialog_clips = map_dialog_clips(clips, script.transcripts, script.dialog_lines)
    return [PlacedSlot(clip.dialog_line_index, clip.position, clip.end) for clip in dialog_clips]


def set_effect_bypass(
    lines: list[str],
    opening_index: int,
    effect_name: str,
    points: Sequence[EnvelopePoint],
    mode: AutomationMode = AutomationMode.OVERWRITE,
    new_parameter: int | str | None = CONTAINER_PARAMETER_COUNT,
    kept_window: tuple[float, float] | None = None,
) -> tuple[list[str], bool]:
    """The effect (or container) opened at `opening_index` in a track's lines, with these bypass points: its bypass
    envelope (after it, before its `WAK`) written in `mode` (`kept_window`: see `write_points_in_mode`), or one added.
    `new_parameter` is the number written in an added envelope (a container: 0; "" none); None: none is added (the
    effect's number is unknown). Also whether it is set."""
    envelope_range, plugin_end_index = _find_bypass_envelope(lines, opening_index)
    if envelope_range is not None:
        start, end = envelope_range
        written = write_points_in_mode(lines[start : end + 1], points, mode, kept_window)
        return [*lines[:start], *written, *lines[end + 1 :]], True
    if new_parameter is None or plugin_end_index is None:
        return lines, False
    indent = indent_of(lines[opening_index])
    new_envelope = write_bypass_envelope(new_parameter, effect_name, points, indent, _INDENT_STEP)
    return [*lines[:plugin_end_index], *new_envelope, *lines[plugin_end_index:]], True


def read_bypass_points(lines: Sequence[str], opening_index: int) -> list[EnvelopePoint]:
    """The points of the bypass automation of the effect opened at `opening_index` (none without one)."""
    envelope_range = _find_bypass_envelope(lines, opening_index)[0]
    if envelope_range is None:
        return []
    start, end = envelope_range
    return read_envelope_points(lines[start : end + 1])


def _find_bypass_envelope(lines: Sequence[str], opening_index: int) -> tuple[tuple[int, int] | None, int | None]:
    """The effect's bypass envelope (its first and last lines), and its `WAK` line (where an envelope is added)."""
    indent = indent_of(lines[opening_index])
    line_index = find_chunk_end(lines, opening_index) + 1
    while line_index < len(lines) and indent_of(lines[line_index]) == indent:
        stripped = lines[line_index].strip()
        if _is_bypass_envelope(stripped):
            return (line_index, find_chunk_end(lines, line_index)), None
        if stripped.startswith(_PLUGIN_END):
            return None, line_index
        line_index = find_chunk_end(lines, line_index) + 1 if stripped.startswith("<") else line_index + 1
    return None, None


def _move_track(
    track: ReaperTrack, places: Sequence[ScriptPlace], ranges: Sequence[PlaceRange]
) -> tuple[ReaperTrack, set[str]]:
    """The track with its place containers' bypass moved (and its send's volume, for a single place)."""
    containers = _list_place_containers(track, places)
    if not containers:
        return track, set()
    lines = list(track.lines)
    for container_index, place in reversed(containers):  # from the end: the indexes before stay right
        times = list_place_times(ranges, place.key)
        lines, _is_set = set_effect_bypass(
            lines, container_index, place.name, build_switch_points(times, EFFECT_PLAYS, EFFECT_BYPASSED)
        )
    if len(containers) == 1:
        times = list_place_times(ranges, containers[0][1].key)
        lines = _move_send_volume(lines, build_switch_points(times, SEND_HEARD, SEND_SILENT))
    return replace(track, lines=tuple(lines)), {place.key for _index, place in containers}


def _list_place_containers(track: ReaperTrack, places: Sequence[ScriptPlace]) -> list[tuple[int, ScriptPlace]]:
    """The line of each container of the track named after a place, with its place."""
    containers = []
    for line_index, line in enumerate(track.lines):
        container_name = read_container_name(line)
        place = match_place(container_name, places) if container_name else None
        if place is not None:
            containers.append((line_index, place))
    return containers


def _move_send_volume(lines: list[str], points: Sequence[EnvelopePoint]) -> list[str]:
    """The track's send volume envelope with these points (nothing when its send's volume is not automated)."""
    track_indent = indent_of(lines[1]) if len(lines) > 1 else ""
    for line_index, line in enumerate(lines):
        if line.strip().startswith(_SEND_VOLUME_OPENING) and indent_of(line) == track_indent:
            envelope_end = find_chunk_end(lines, line_index)
            moved = replace_envelope_points(lines[line_index : envelope_end + 1], points)
            return [*lines[:line_index], *moved, *lines[envelope_end + 1 :]]
    return lines


def _is_bypass_envelope(stripped_line: str) -> bool:
    words = stripped_line.split()
    return len(words) > 1 and words[0] == _PARAMETER_ENVELOPE_OPENING and words[1].endswith(_BYPASS_ENVELOPE_MARK)
