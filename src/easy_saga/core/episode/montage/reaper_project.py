"""A montage plan written as a Reaper project (`.rpp`).

An `.rpp` file is Reaper's text format: nested chunks (`<TRACK` … `>`) of one setting per line. Folders are not
nested chunks: the tracks are a flat list, and each track's `ISBUS` says how the folder depth changes after it
(`ISBUS 1 1` opens a folder, `ISBUS 2 -n` is the last track of n folders, `ISBUS 0 0` changes nothing). Reaper fills
every setting left out with its defaults. Every clip fades in and out over the plan's `clip_fade_seconds` (at most
half the clip); a muted track has `MUTESOLO 1`; a colored track or folder has `PEAKCOL` (Reaper's custom color flag
plus the color as red | green << 8 | blue << 16). The audio files are referenced, never copied or changed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.core.common.reaper_text import quote_for_reaper
from easy_saga.core.episode.montage.montage_plan import MontageClip, MontageFolder, MontagePlan

REAPER_PROJECT_EXTENSION = "rpp"
# Reaper's source type for each audio file extension the rushes may have (audio_formats.SUPPORTED_AUDIO_EXTENSIONS).
_SOURCE_TYPES = {"wav": "WAVE", "aiff": "WAVE", "aif": "WAVE", "mp3": "MP3", "flac": "FLAC", "ogg": "VORBIS"}
_INDENT = "  "
_CUSTOM_COLOR_FLAG = 0x1000000  # without it Reaper ignores the color


@dataclass(frozen=True)
class _FlatTrack:
    """A track in Reaper's flat list: its name, its clips, the folder depth change after it, whether it is muted
    (never a folder: it would mute its tracks) and its color ("" for Reaper's own)."""

    name: str
    clips: tuple[MontageClip, ...]
    depth_change: int
    is_muted: bool = False
    color: str = ""


def write_reaper_project(montage_plan: MontagePlan) -> str:
    """The text of the `.rpp` file of the montage."""
    lines = ['<REAPER_PROJECT 0.1 "7.0" 0']
    for flat_track in _flatten_folders(montage_plan.list_folders()):
        lines.extend(_write_track(flat_track, montage_plan.clip_fade_seconds))
    lines.append(">")
    return "\n".join(lines) + "\n"


def save_reaper_project(montage_plan: MontagePlan, project_path: Path) -> None:
    """Write the montage to `project_path` (replaced if it exists). Raises OSError when it cannot be written."""
    project_path.write_text(write_reaper_project(montage_plan), encoding="utf-8")


def _flatten_folders(folders: Sequence[MontageFolder]) -> list[_FlatTrack]:
    """The folders and tracks in Reaper's order; the last track of each folder closes it."""
    flat_tracks: list[_FlatTrack] = []
    for folder in folders:
        children = _flatten_folders(folder.folders) + [
            _FlatTrack(track.name, track.clips, 0, track.is_muted, track.color) for track in folder.tracks
        ]
        if not children:  # an empty folder is written as a plain track: a folder must have a last track to close it
            flat_tracks.append(_FlatTrack(folder.name, (), 0, color=folder.color))
            continue
        children[-1] = replace(children[-1], depth_change=children[-1].depth_change - 1)
        flat_tracks.append(_FlatTrack(folder.name, (), 1, color=folder.color))
        flat_tracks.extend(children)
    return flat_tracks


def _write_track(flat_track: _FlatTrack, fade_seconds: float) -> list[str]:
    lines = [
        f"{_INDENT}<TRACK",
        f"{_INDENT * 2}NAME {quote_for_reaper(flat_track.name)}",
        f"{_INDENT * 2}{_write_isbus(flat_track)}",
    ]
    if flat_track.color:
        lines.append(f"{_INDENT * 2}PEAKCOL {_to_reaper_color(flat_track.color)}")
    if flat_track.is_muted:
        lines.append(f"{_INDENT * 2}MUTESOLO 1 0 0")
    for clip in flat_track.clips:
        lines.extend(_write_item(clip, fade_seconds))
    lines.append(f"{_INDENT}>")
    return lines


def _to_reaper_color(color: str) -> int:
    """ "#rrggbb" as Reaper writes a custom color in its projects: red in the low byte, then green, then blue."""
    red_green_blue = bytes.fromhex(color.removeprefix("#"))
    return _CUSTOM_COLOR_FLAG | int.from_bytes(red_green_blue, "little")  # little: red is the low byte


def _write_isbus(flat_track: _FlatTrack) -> str:
    if flat_track.depth_change > 0:
        return "ISBUS 1 1"
    if flat_track.depth_change < 0:
        return f"ISBUS 2 {flat_track.depth_change}"
    return "ISBUS 0 0"


def _write_item(clip: MontageClip, fade_seconds: float) -> list[str]:
    """A media item: where it is, how long, its fades, where it starts in the file, its volume (linear) and its file.
    Its fades last at most half of it each, so they never overlap."""
    item_indent = _INDENT * 3
    item_fade_seconds = _format_number(min(fade_seconds, clip.length_seconds / 2))
    volume = 10 ** (clip.gain_db / 20)
    extension = Path(clip.rush_path).suffix.lower().removeprefix(".")
    return [
        f"{_INDENT * 2}<ITEM",
        f"{item_indent}POSITION {_format_number(clip.position_seconds)}",
        f"{item_indent}LENGTH {_format_number(clip.length_seconds)}",
        f"{item_indent}FADEIN 1 {item_fade_seconds} 0 1 0 0 0",
        f"{item_indent}FADEOUT 1 {item_fade_seconds} 0 1 0 0 0",
        f"{item_indent}SOFFS {_format_number(clip.rush_start_seconds)}",
        f"{item_indent}VOLPAN {_format_number(volume)} 0 1 -1",
        f"{item_indent}NAME {quote_for_reaper(clip.name)}",
        f"{item_indent}<SOURCE {_SOURCE_TYPES.get(extension, 'WAVE')}",
        f"{item_indent}{_INDENT}FILE {quote_for_reaper(clip.rush_path)}",
        f"{item_indent}>",
        f"{_INDENT * 2}>",
    ]


def _format_number(value: float) -> str:
    """Seconds and factors to the microsecond, without useless zeros ("1.5", "0")."""
    return f"{value:.6f}".rstrip("0").rstrip(".")
