"""A montage plan written as a Reaper project (`.rpp`).

An `.rpp` file is Reaper's text format: nested chunks (`<TRACK` … `>`) of one setting per line. Folders are not
nested chunks: the tracks are a flat list, and each track's `ISBUS` says how the folder depth changes after it
(`ISBUS 1 1` opens a folder, `ISBUS 2 -n` is the last track of n folders, `ISBUS 0 0` changes nothing). Reaper fills
every setting left out with its defaults. Every clip fades in and out over the plan's `clip_fade_seconds` (at most
half the clip); a muted track has `MUTESOLO 1`; a colored track or folder has `PEAKCOL` (Reaper's custom color flag
plus the color as red | green << 8 | blue << 16), a colored clip `COLOR <same value> B`; a folder with plugins its
`<FXCHAIN>` (`reaper_fx_chain.py`), a place's track or folder its containers there too; a track or folder receiving a
send from a folder (a place's) has `AUXRECV <the folder's index>` and, when its volume is automated, its `<AUXVOLENV>`
(`core/reaper/reaper_envelopes.py`). The audio files are referenced, never copied or changed.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.reaper.reaper_envelopes import write_send_volume_envelope
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.core.reaper.reaper_text import quote_for_reaper
from easy_saga.core.episode.montage.montage_model import (
    MontageClip,
    MontageFolder,
    MontagePlan,
    MontageReceive,
    MontageTrack,
)
from easy_saga.core.reaper.reaper_folders import flatten_tree, write_isbus
from easy_saga.core.reaper.reaper_fx_chain import FindPreset, ReaperContainer, write_fx_chain

REAPER_PROJECT_EXTENSION = "rpp"
# Reaper's source type for each audio file extension the rushes may have (audio_formats.SUPPORTED_AUDIO_EXTENSIONS).
_SOURCE_TYPES = {"wav": "WAVE", "aiff": "WAVE", "aif": "WAVE", "mp3": "MP3", "flac": "FLAC", "ogg": "VORBIS"}
_INDENT = "  "
_CUSTOM_COLOR_FLAG = 0x1000000  # without it Reaper ignores the color


@dataclass(frozen=True)
class _FlatTrack:
    """A track in Reaper's flat list: its name, its clips, the folder depth change after it, whether it is muted
    (never a folder: it would mute its tracks), its color ("" for Reaper's own) and its effects."""

    name: str
    clips: tuple[MontageClip, ...]
    depth_change: int
    is_muted: bool = False
    color: str = ""
    plugins: tuple[ReaperPlugin, ...] = ()
    containers: tuple[ReaperContainer, ...] = ()
    receives: tuple[MontageReceive, ...] = ()
    is_folder: bool = False


def write_reaper_project(montage_plan: MontagePlan, find_preset: FindPreset | None = None) -> str:
    """The text of the `.rpp` file of the montage (`find_preset`: the data of the plugins' chosen presets)."""
    lines = ['<REAPER_PROJECT 0.1 "7.0" 0']
    for track_lines in write_montage_tracks(montage_plan.list_folders(), montage_plan.clip_fade_seconds, find_preset):
        lines.extend(track_lines)
    lines.append(">")
    return "\n".join(lines) + "\n"


def write_montage_tracks(
    folders: Sequence[MontageFolder],
    fade_seconds: float,
    find_preset: FindPreset | None = None,
    source_indexes: Mapping[str, int] | None = None,
) -> list[list[str]]:
    """The lines of each track of these folders, in Reaper's order (a track's lines as a project read from disk holds
    them: `reaper_project_reading.ReaperTrack`). A send goes to the folder of its name among them, or to the index
    `source_indexes` gives (a folder already in a project the tracks are added to)."""
    flat_tracks = _flatten_folders(folders)
    folder_indexes = {**_index_folders(flat_tracks), **(source_indexes or {})}
    return [_write_track(flat_track, fade_seconds, find_preset, folder_indexes) for flat_track in flat_tracks]


def save_reaper_project(montage_plan: MontagePlan, project_path: Path, find_preset: FindPreset | None = None) -> None:
    """Write the montage to `project_path` (replaced if it exists). Raises OSError when it cannot be written."""
    write_text_atomically(project_path, write_reaper_project(montage_plan, find_preset))


def _flatten_folders(folders: Sequence[MontageFolder]) -> list[_FlatTrack]:
    """The folders and tracks in Reaper's order; the last track of each folder closes it."""
    flat_tracks = []
    for node, depth_change in flatten_tree(folders, _list_montage_children):
        if isinstance(node, MontageFolder):
            flat_tracks.append(
                _FlatTrack(
                    node.name,
                    (),
                    depth_change,
                    color=node.color,
                    plugins=node.plugins,
                    containers=node.containers,
                    receives=node.receives,
                    is_folder=True,
                )
            )
        else:
            flat_tracks.append(
                _FlatTrack(
                    node.name,
                    node.clips,
                    depth_change,
                    node.is_muted,
                    node.color,
                    containers=node.containers,
                    receives=node.receives,
                )
            )
    return flat_tracks


def _index_folders(flat_tracks: Sequence[_FlatTrack]) -> dict[str, int]:
    """Each folder's index in Reaper's flat list, by name (the first folder of a name), for the sends."""
    folder_indexes: dict[str, int] = {}
    for index, flat_track in enumerate(flat_tracks):
        if flat_track.is_folder:
            folder_indexes.setdefault(flat_track.name, index)
    return folder_indexes


def _list_montage_children(node: MontageFolder | MontageTrack) -> tuple[MontageFolder | MontageTrack, ...]:
    if isinstance(node, MontageFolder):
        return (*node.folders, *node.tracks)
    return ()


def _write_track(
    flat_track: _FlatTrack,
    fade_seconds: float,
    find_preset: FindPreset | None = None,
    folder_indexes: dict[str, int] | None = None,
) -> list[str]:
    lines = [
        f"{_INDENT}<TRACK",
        f"{_INDENT * 2}NAME {quote_for_reaper(flat_track.name)}",
        f"{_INDENT * 2}{write_isbus(flat_track.depth_change)}",
    ]
    if flat_track.color:
        lines.append(f"{_INDENT * 2}PEAKCOL {_to_reaper_color(flat_track.color)}")
    if flat_track.is_muted:
        lines.append(f"{_INDENT * 2}MUTESOLO 1 0 0")
    for receive in flat_track.receives:
        lines.extend(_write_receive(receive, (folder_indexes or {}).get(receive.source_name)))
    lines.extend(write_fx_chain(flat_track.plugins, _INDENT * 2, _INDENT, find_preset, flat_track.containers))
    for clip in flat_track.clips:
        lines.extend(_write_item(clip, fade_seconds))
    lines.append(f"{_INDENT}>")
    return lines


def _write_receive(receive: MontageReceive, source_index: int | None) -> list[str]:
    """A send received from the folder at `source_index` (as Reaper saves it), its volume envelope after it when
    automated; nothing when the folder is not in the project."""
    if source_index is None:
        return []
    volume_lines = (
        write_send_volume_envelope(receive.volume_points, _INDENT * 2, _INDENT) if receive.volume_points else []
    )
    return [f"{_INDENT * 2}AUXRECV {source_index} 0 1 0 0 0 0 0 0 -1:U 0 -1 ''", *volume_lines]


def _to_reaper_color(color: str) -> int:
    """ "#rrggbb" as Reaper writes a custom color in its projects: red in the low byte, then green, then blue."""
    red_green_blue = bytes.fromhex(color.removeprefix("#"))
    return _CUSTOM_COLOR_FLAG | int.from_bytes(red_green_blue, "little")  # little: red is the low byte


def _write_item(clip: MontageClip, fade_seconds: float) -> list[str]:
    """A media item: where it is, how long, its fades, where it starts in the file, its volume (linear) and its file.
    Its fades last at most half of it each, so they never overlap."""
    item_indent = _INDENT * 3
    item_fade_seconds = _format_number(min(fade_seconds, clip.length_seconds / 2))
    volume = 10 ** (clip.gain_db / 20)
    extension = Path(clip.rush_path).suffix.lower().removeprefix(".")
    color_lines = [f"{item_indent}COLOR {_to_reaper_color(clip.color)} B"] if clip.color else []
    return [
        f"{_INDENT * 2}<ITEM",
        f"{item_indent}POSITION {_format_number(clip.position_seconds)}",
        f"{item_indent}LENGTH {_format_number(clip.length_seconds)}",
        f"{item_indent}FADEIN 1 {item_fade_seconds} 0 1 0 0 0",
        f"{item_indent}FADEOUT 1 {item_fade_seconds} 0 1 0 0 0",
        f"{item_indent}SOFFS {_format_number(clip.rush_start_seconds)}",
        f"{item_indent}VOLPAN {_format_number(volume)} 0 1 -1",
        f"{item_indent}NAME {quote_for_reaper(clip.name)}",
        *color_lines,
        f"{item_indent}<SOURCE {_SOURCE_TYPES.get(extension, 'WAVE')}",
        f"{item_indent}{_INDENT}FILE {quote_for_reaper(clip.rush_path)}",
        f"{item_indent}>",
        f"{_INDENT * 2}>",
    ]


def _format_number(value: float) -> str:
    """Seconds and factors to the microsecond, without useless zeros ("1.5", "0")."""
    return f"{value:.6f}".rstrip("0").rstrip(".")
