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
    EFFECT_BYPASSED,
    EFFECT_PLAYS,
    SEND_HEARD,
    SEND_SILENT,
    EnvelopePoint,
    build_switch_points,
    replace_envelope_points,
    write_bypass_envelope,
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
    clips = list_heard_clips(project, project_folder)
    dialog_clips = map_dialog_clips(clips, script.transcripts, script.dialog_lines)
    slots = [PlacedSlot(clip.dialog_line_index, clip.position, clip.end) for clip in dialog_clips]
    ranges = build_place_ranges(slots, script.place_lines)
    moved_keys: set[str] = set()
    tracks = []
    for track in project.tracks:
        moved_track, track_keys = _move_track(track, script.places, ranges)
        tracks.append(moved_track)
        moved_keys |= track_keys
    moved_names = tuple(place.name for place in script.places if place.key in moved_keys)
    missing_names = tuple(place.name for place in script.places if place.key not in moved_keys)
    return AutomationMove(replace(project, tracks=tuple(tracks)), moved_names, missing_names)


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
        lines = _move_container_bypass(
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


def _move_container_bypass(
    lines: list[str], container_index: int, place_name: str, points: Sequence[EnvelopePoint]
) -> list[str]:
    """The container's bypass envelope (after it, before its `WAK`) with these points, added when it had none."""
    container_end = find_chunk_end(lines, container_index)
    indent = indent_of(lines[container_index])
    line_index = container_end + 1
    while line_index < len(lines) and indent_of(lines[line_index]) == indent:
        stripped = lines[line_index].strip()
        if _is_bypass_envelope(stripped):
            envelope_end = find_chunk_end(lines, line_index)
            moved = replace_envelope_points(lines[line_index : envelope_end + 1], points)
            return [*lines[:line_index], *moved, *lines[envelope_end + 1 :]]
        if stripped.startswith(_PLUGIN_END):
            new_envelope = write_bypass_envelope(CONTAINER_PARAMETER_COUNT, place_name, points, indent, _INDENT_STEP)
            return [*lines[:line_index], *new_envelope, *lines[line_index:]]
        line_index = find_chunk_end(lines, line_index) + 1 if stripped.startswith("<") else line_index + 1
    return lines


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
