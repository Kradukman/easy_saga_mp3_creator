"""A Reaper project (`.rpp`) read to be changed and written back: its tracks, their clips and their folders.

An `.rpp` is nested chunks (`<TRACK` … `>`) of one setting per line (see `reaper_project.py`). Only what the tidying
needs is understood: a track's name, its folder depth change (ISBUS), its mute (MUTESOLO), its clips (`<ITEM>` chunks,
with their POSITION and LENGTH), its receives (AUXRECV: the index of the track sending to it) and whether it carries
something a removal would lose (effects, an envelope with points, a hardware output). Every other line is kept as it
was, so a project read then written without a change is the same text. Reaper writes a track's items after its own
settings, and its tracks one after the other: what comes before the first track and after the last one is kept as is.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from easy_saga.core.reaper.reaper_text import quote_for_reaper, split_reaper_line
from easy_saga.core.reaper.reaper_folders import write_isbus

_EFFECT_CHAINS = ("<FXCHAIN", "<FXCHAIN_REC")  # the track's effects and its input effects


@dataclass(frozen=True)
class ReaperItem:
    """A clip: where it starts, how long it lasts (seconds) and its chunk's lines, moved whole."""

    position: float
    length: float
    lines: tuple[str, ...]

    @property
    def end(self) -> float:
        """Where the item ends, in seconds."""
        return self.position + self.length


@dataclass(frozen=True)
class ReaperTrack:
    """A track: its own lines (`<TRACK` to `>`, its items left out) and its items."""

    lines: tuple[str, ...]
    items: tuple[ReaperItem, ...] = ()

    @property
    def name(self) -> str:
        """The track's name ("" when it has none)."""
        words = self._find_words("NAME")
        return words[1] if len(words) > 1 else ""

    @property
    def depth_change(self) -> int:
        """How the track changes the folder depth (ISBUS): 1 opens a folder, a negative number closes some."""
        words = self._find_words("ISBUS")
        return int(words[2]) if len(words) > 2 else 0

    @property
    def is_muted(self) -> bool:
        """Muted in Reaper (`MUTESOLO 1 …`): it is not heard, nor are a folder's tracks."""
        words = self._find_words("MUTESOLO")
        return len(words) > 1 and words[1] != "0"

    @property
    def receive_sources(self) -> tuple[int, ...]:
        """The index of each track sending to this one."""
        receive_lines = [line for line in self._list_own_lines() if _is_setting(line, "AUXRECV")]
        return tuple(int(split_reaper_line(line)[1]) for line in receive_lines)

    @property
    def has_own_extras(self) -> bool:
        """Effects, an envelope with points, a receive or a hardware output: lost if the track is removed (a send
        from it is seen on the track receiving it)."""
        own_settings = self._list_own_lines()
        if any(_is_setting(line, "AUXRECV") or _is_setting(line, "HWOUT") for line in own_settings):
            return True
        return any(_has_effects(chunk) or _has_envelope_points(chunk) for chunk in self._list_sub_chunks())

    def with_name(self, name: str) -> "ReaperTrack":
        """The track renamed."""
        return self._with_setting("NAME", f"NAME {quote_for_reaper(name)}")

    def with_depth_change(self, depth_change: int) -> "ReaperTrack":
        """The track with another folder depth change (ISBUS)."""
        return self._with_setting("ISBUS", write_isbus(depth_change))

    def with_unmuted(self) -> "ReaperTrack":
        """The track not muted (itself when it was not)."""
        words = self._find_words("MUTESOLO")
        if len(words) < 2 or words[1] == "0":
            return self
        return self._with_setting("MUTESOLO", " ".join(["MUTESOLO", "0", *words[2:]]))

    def with_receive_sources(self, new_index_by_old: dict[int, int]) -> "ReaperTrack":
        """Each receive from the track now at the new index; a receive whose track is gone is removed."""
        own_line_indexes = set(self._list_own_line_indexes())
        kept_lines = []
        for line_index, line in enumerate(self.lines):
            if line_index not in own_line_indexes or not _is_setting(line, "AUXRECV"):
                kept_lines.append(line)
                continue
            words = line.strip().split(" ")
            new_index = new_index_by_old.get(int(words[1]))
            if new_index is not None:
                kept_lines.append(_indent_of(line) + " ".join(["AUXRECV", str(new_index), *words[2:]]))
        return replace(self, lines=tuple(kept_lines))

    def _find_words(self, setting: str) -> list[str]:
        for line in self._list_own_lines():
            if _is_setting(line, setting):
                return split_reaper_line(line)
        return []

    def _with_setting(self, setting: str, new_setting: str) -> "ReaperTrack":
        """The setting's line replaced (indented as it was), or added after `<TRACK` when the track has none."""
        lines = list(self.lines)
        for line_index in self._list_own_line_indexes():
            if _is_setting(lines[line_index], setting):
                lines[line_index] = _indent_of(lines[line_index]) + new_setting
                return replace(self, lines=tuple(lines))
        lines.insert(1, _indent_of(lines[0]) + "  " + new_setting)
        return replace(self, lines=tuple(lines))

    def _list_own_lines(self) -> list[str]:
        return [self.lines[line_index] for line_index in self._list_own_line_indexes()]

    def _list_own_line_indexes(self) -> list[int]:
        """The track's own settings: the lines directly inside `<TRACK`, not those of its sub-chunks."""
        own_line_indexes = []
        depth = 0
        for line_index in range(1, len(self.lines) - 1):
            stripped = self.lines[line_index].strip()
            if depth == 0 and not stripped.startswith("<") and stripped != ">":
                own_line_indexes.append(line_index)
            depth += _count_depth_change(stripped)
        return own_line_indexes

    def list_fx_chain_lines(self) -> list[str]:
        """The stripped lines of the track's effects chunk (`<FXCHAIN` to its `>`), or [] without effects."""
        return next((chunk for chunk in self._list_sub_chunks() if chunk[0].split()[0] == "<FXCHAIN"), [])

    def _list_sub_chunks(self) -> list[list[str]]:
        """The stripped lines of each chunk directly inside the track (effects, envelopes…)."""
        chunks: list[list[str]] = []
        depth = 0
        for line in self.lines[1:-1]:
            stripped = line.strip()
            if depth > 0 or stripped.startswith("<"):
                if depth == 0:
                    chunks.append([])
                chunks[-1].append(stripped)
            depth += _count_depth_change(stripped)
        return chunks


@dataclass(frozen=True)
class ReaperProject:
    """The lines before the first track, the tracks in order, the lines after the last one (the project's `>`)."""

    head_lines: tuple[str, ...]
    tracks: tuple[ReaperTrack, ...]
    tail_lines: tuple[str, ...]


@dataclass(frozen=True)
class TrackNode:
    """A track in the folder tree: its index in the project and the tracks of its folder (none for a plain track)."""

    index: int
    children: tuple["TrackNode", ...] = ()


def read_reaper_project(project_text: str) -> ReaperProject:
    """The project of an `.rpp` file's text. Raises ValueError when it is not a Reaper project."""
    lines = project_text.splitlines()
    if not lines or not lines[0].strip().startswith("<REAPER_PROJECT"):
        raise ValueError("not a Reaper project")
    head_lines: list[str] = []
    tracks: list[ReaperTrack] = []
    tail_lines: list[str] = []
    line_index = 0
    depth = 0
    while line_index < len(lines):
        stripped = lines[line_index].strip()
        if depth == 1 and stripped.startswith("<TRACK"):
            chunk_end = _find_chunk_end(lines, line_index)
            tracks.append(_read_track(lines[line_index:chunk_end]))
            line_index = chunk_end
            continue
        (tail_lines if tracks else head_lines).append(lines[line_index])
        depth += _count_depth_change(stripped)
        line_index += 1
    if depth != 0:
        raise ValueError("not a Reaper project")
    return ReaperProject(tuple(head_lines), tuple(tracks), tuple(tail_lines))


def write_reaper_project_text(project: ReaperProject) -> str:
    """The `.rpp` text of the project: each track's own lines, its items before its closing `>`."""
    lines = list(project.head_lines)
    for track in project.tracks:
        lines.extend(track.lines[:-1])
        for item in track.items:
            lines.extend(item.lines)
        lines.append(track.lines[-1])
    lines.extend(project.tail_lines)
    return "\n".join(lines) + "\n"


def build_track_tree(tracks: tuple[ReaperTrack, ...]) -> tuple[TrackNode, ...]:
    """The tracks as Reaper shows them: each folder with its tracks. A depth closing more folders than are open
    closes them all, as Reaper does; folders still open at the end are closed by the last track."""
    root_children: list[TrackNode] = []
    open_folders: list[tuple[int, list[TrackNode]]] = []  # a folder's index and the children gathered so far
    for track_index, track in enumerate(tracks):
        siblings = open_folders[-1][1] if open_folders else root_children
        if track.depth_change > 0:
            open_folders.append((track_index, []))
            continue
        siblings.append(TrackNode(track_index))
        for _closed in range(min(-track.depth_change, len(open_folders))):
            _close_folder(open_folders, root_children)
    while open_folders:
        _close_folder(open_folders, root_children)
    return tuple(root_children)


def rebuild_tracks(flat_tracks: Sequence[tuple[int | None, ReaperTrack, int]]) -> tuple[ReaperTrack, ...]:
    """The tracks in a new order (`(index in the project or None for a new track, track, folder depth change)`, as
    `reaper_folders.flatten_tree` gives them): each gets its ISBUS, and each send its source's new index (a send whose
    source is gone is removed). A new track's sends are written with the project's old indexes: they follow too."""
    new_index_by_old = {
        index: new_index for new_index, (index, _track, _depth) in enumerate(flat_tracks) if index is not None
    }
    return tuple(
        track.with_depth_change(depth_change).with_receive_sources(new_index_by_old)
        for _index, track, depth_change in flat_tracks
    )


def build_empty_track(name: str) -> ReaperTrack:
    """A new track with only its name: Reaper gives it its defaults (and an id) when it opens the project."""
    return ReaperTrack(("  <TRACK", f"    NAME {quote_for_reaper(name)}", f"    {write_isbus(0)}", "  >"))


def _close_folder(open_folders: list[tuple[int, list[TrackNode]]], root_children: list[TrackNode]) -> None:
    folder_index, children = open_folders.pop()
    parent_children = open_folders[-1][1] if open_folders else root_children
    parent_children.append(TrackNode(folder_index, tuple(children)))


def _read_track(chunk_lines: list[str]) -> ReaperTrack:
    """The track's own lines and its items (the `<ITEM` chunks directly inside it)."""
    own_lines: list[str] = []
    items: list[ReaperItem] = []
    line_index = 0
    depth = 0
    while line_index < len(chunk_lines):
        stripped = chunk_lines[line_index].strip()
        if depth == 1 and stripped.startswith("<ITEM"):
            chunk_end = _find_chunk_end(chunk_lines, line_index)
            items.append(_read_item(tuple(chunk_lines[line_index:chunk_end])))
            line_index = chunk_end
            continue
        own_lines.append(chunk_lines[line_index])
        depth += _count_depth_change(stripped)
        line_index += 1
    return ReaperTrack(tuple(own_lines), tuple(items))


def _read_item(item_lines: tuple[str, ...]) -> ReaperItem:
    settings = {}
    depth = 0
    for line in item_lines[1:-1]:
        stripped = line.strip()
        if depth == 0 and (_is_setting(line, "POSITION") or _is_setting(line, "LENGTH")):
            setting, value = stripped.split(" ", 1)
            settings[setting] = float(value.split(" ")[0])
        depth += _count_depth_change(stripped)
    return ReaperItem(settings.get("POSITION", 0.0), settings.get("LENGTH", 0.0), item_lines)


def _find_chunk_end(lines: list[str], start_index: int) -> int:
    """The index after the `>` closing the chunk opened at `start_index`."""
    depth = 0
    for line_index in range(start_index, len(lines)):
        depth += _count_depth_change(lines[line_index].strip())
        if depth == 0:
            return line_index + 1
    raise ValueError("not a Reaper project")


def _count_depth_change(stripped_line: str) -> int:
    if stripped_line.startswith("<"):
        return 1
    return -1 if stripped_line == ">" else 0


def _is_setting(line: str, setting: str) -> bool:
    stripped = line.strip()
    return stripped == setting or stripped.startswith(setting + " ")


def _indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _has_effects(chunk: list[str]) -> bool:
    """An effect chain holding at least one effect (each effect is a chunk inside it)."""
    return chunk[0].split(" ")[0] in _EFFECT_CHAINS and any(line.startswith("<") for line in chunk[1:])


def _has_envelope_points(chunk: list[str]) -> bool:
    """An envelope (VOLENV2, PANENV2, MUTEENV…) with points: automation."""
    return "ENV" in chunk[0].split(" ")[0] and any(line.startswith("PT ") for line in chunk)
