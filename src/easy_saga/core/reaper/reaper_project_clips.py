"""The clips heard in a Reaper project: where each is in the project, and which part of which audio file it plays.

A clip (`<ITEM>`) has its `POSITION` and `LENGTH` in the project (seconds), its `SOFFS` (where it starts in its file),
its `NAME` and its source (`<SOURCE WAVE` … `FILE "path"`); a muted clip has `MUTE 1`. A clip is heard when it is not
muted and its track is not muted, nor any folder around it. A clip with several takes plays its first one here.
"""

from dataclasses import dataclass

from easy_saga.core.reaper.reaper_project_reading import ReaperItem, ReaperProject, TrackNode, build_track_tree
from easy_saga.core.reaper.reaper_text import split_reaper_line


@dataclass(frozen=True)
class ProjectClip:
    """A heard clip: its place and length in the project, its audio file and where it starts in it, its name."""

    position: float
    length: float
    source_path: str
    source_offset: float
    name: str

    @property
    def end(self) -> float:
        return self.position + self.length


def list_heard_clips(project: ReaperProject) -> list[ProjectClip]:
    """Every heard clip with an audio file, in project order (by position)."""
    clips: list[ProjectClip] = []
    _gather_heard_clips(project, build_track_tree(project.tracks), clips)
    return sorted(clips, key=lambda clip: clip.position)


def _gather_heard_clips(project: ReaperProject, nodes: tuple[TrackNode, ...], clips: list[ProjectClip]) -> None:
    for node in nodes:
        track = project.tracks[node.index]
        if track.is_muted:
            continue  # nor its folder's tracks
        clips.extend(clip for clip in map(_read_clip, track.items) if clip is not None)
        _gather_heard_clips(project, node.children, clips)


def _read_clip(item: ReaperItem) -> ProjectClip | None:
    """A clip's settings and its first source file; None when it is muted or has no file."""
    settings = _read_own_settings(item.lines)
    source_path = next(
        (split_reaper_line(line.strip())[1] for line in item.lines if line.strip().startswith("FILE ")), ""
    )
    if settings.get("MUTE", ["0"])[0] != "0" or not source_path:
        return None
    name = settings.get("NAME", [""])[0]
    source_offset = float(settings.get("SOFFS", ["0"])[0])
    return ProjectClip(item.position, item.length, source_path, source_offset, name)


def _read_own_settings(item_lines: tuple[str, ...]) -> dict[str, list[str]]:
    """The clip's own settings (not those of its sub-chunks: its source, its envelopes), by name."""
    settings: dict[str, list[str]] = {}
    depth = 0
    for line in item_lines[1:-1]:
        stripped = line.strip()
        is_own_setting = depth == 0 and stripped and not stripped.startswith("<") and stripped != ">"
        if is_own_setting:
            words = split_reaper_line(stripped)
            settings.setdefault(words[0], words[1:])
        if stripped.startswith("<"):
            depth += 1
        elif stripped == ">":
            depth -= 1
    return settings
