"""Tidying a Reaper project being edited: each character's clips gathered on the fewest tracks, empty tracks removed.

A character's folder is packed. It is found at any depth (`_Context.recognize`), in this order: the kind the user
chose for it, the kind the project saved for its name, a name holding a character's name as a whole word (a
character of the project, under its name or one of its script names, or a speaker of the episode: "Joe (phone)" is
Joe's), then any folder right inside a Characters folder ("Characters", "Personnages"…) whose name is not a Sound
design, Music or Ambiance one. Its Good take, Bad take and Improvisation folders are merged into it. Its other
folders (one per recording setup) are packed on their own: "Joe ▸ Phone" gets "Joe Phone 1"…

Packing: the clips of the merged tracks, by time, each on the lowest track free at its time. Clips that already
overlapped on one track (a crossfade) stay together. The tracks used are the first ones of the group, in Reaper's
order: they keep their effects and settings, are renamed "<prefix> 1", "<prefix> 2"… and are all heard. A clip
moves whole (its takes, fades, volume, mute).

Then the tracks left without clips, and the folders left empty, are removed. One that carries something a removal
would lose (effects, a send or a receive, an automation, a hardware output) is removed only when the user says so
(`TidyingPlan.asked_tracks`); kept, it stays without clips.

Optionally a Sound design, Music or Ambiance folder is packed the same way, with its name as prefix (tracks of that
kind side by side, outside any folder, are packed together). It is found by its name (`recognize_track_kind`, French
or English) or chosen by the user. Nothing else is changed.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum
from pathlib import Path

from easy_saga.core.common.file_writing import find_free_path, format_file_date
from easy_saga.core.common.text_folding import fold_text
from easy_saga.core.reaper.reaper_folders import flatten_tree
from easy_saga.core.reaper.reaper_project_reading import (
    ReaperItem,
    ReaperProject,
    ReaperTrack,
    TrackNode,
    build_empty_track,
    build_track_tree,
    rebuild_tracks,
)
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern
from easy_saga.core.project.project_model import ProjectCharacter

REAPER_BACKUPS_FOLDER_NAME = "reaper_backups"
_TIDIED_SUFFIX = " tidied"
_TIME_TOLERANCE_SECONDS = 1e-6  # times are to the microsecond: a clip starting where another ends is beside it
_TRAILING_NUMBER = re.compile(r"\s*\d+$")


class TrackKind(Enum):
    """What a track or folder holds (the value is saved with the project); only a folder is a character's."""

    NONE = "none"
    CHARACTER = "character"
    SOUND_DESIGN = "sound_design"
    MUSIC = "music"
    AMBIANCE = "ambiance"


# The names of each kind, folded (lower case, no accents), French and English.
_KIND_NAMES = {
    TrackKind.SOUND_DESIGN: ("sound design", "design sonore", "bruitage", "bruitages", "sound fx", "sfx"),
    TrackKind.MUSIC: ("music", "musics", "musique", "musiques"),
    TrackKind.AMBIANCE: ("ambiance", "ambiances", "ambience", "ambiences"),
}
# The take folders of the montage (`MontageNames`), folded, French and English; the user's language is added.
_TAKE_FOLDER_NAMES = ("good take", "bad take", "improvisation", "bonne prise", "prise ratee")
# The folder holding the characters' folders, folded, French and English; the user's language is added.
_CHARACTERS_FOLDER_NAMES = ("characters", "character", "personnages", "personnage")


class FoundBy(Enum):
    """How a track's kind was found."""

    CHOSEN = "chosen"  # by the user, in the tab
    SAVED = "saved"  # the project remembers the kind of that name
    NAME = "name"  # its name says it (a character's name, "Musique"…)
    CHARACTERS_FOLDER = "characters_folder"  # right inside the Characters folder
    NONE = "none"  # nothing: its kind is NONE


@dataclass(frozen=True)
class ProjectTrack:
    """A track or folder as the user sees it: its depth in the folders, its kind and how it was found."""

    index: int
    name: str
    depth: int
    is_folder: bool
    kind: TrackKind
    found_by: FoundBy


@dataclass(frozen=True)
class TidyingChoices:
    """What to tidy.

    Attributes:
        characters: The project's characters (their names and script names).
        speakers: The episode's speakers.
        kinds_by_index: The kinds the user chose, by track index (CHARACTER is kept for folders only).
        kinds_to_tidy: The kinds packed along with the characters.
        take_folder_names: The take folders' names in the user's language, added to the known ones.
        saved_kinds: The kinds the project remembers, by `get_track_kind_key`.
        characters_folder_names: The Characters folder's name in the user's language, added to the known ones.
    """

    characters: tuple[ProjectCharacter, ...] = ()
    speakers: tuple[str, ...] = ()
    kinds_by_index: Mapping[int, TrackKind] = field(default_factory=dict)
    kinds_to_tidy: frozenset[TrackKind] = frozenset()
    take_folder_names: tuple[str, ...] = ()
    saved_kinds: Mapping[str, TrackKind] = field(default_factory=dict)
    characters_folder_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class AskedTrack:
    """A track or folder to remove that carries effects, sends or automation: removed only if the user says so."""

    index: int
    name: str
    is_folder: bool


@dataclass(frozen=True)
class _TidyNode:
    """A track of the tidied project: its index in the project (None: new), its track, its folder's tracks; whether
    it was a folder, is left without clips by the packing, and carries something a removal would lose."""

    index: int | None
    track: ReaperTrack
    children: tuple["_TidyNode", ...] = ()
    was_folder: bool = False
    is_leftover: bool = False
    has_extras: bool = False


@dataclass(frozen=True)
class TidyingPlan:
    """The project tidied, before the user's answer about `asked_tracks`."""

    project: ReaperProject
    nodes: tuple[_TidyNode, ...]
    asked_tracks: tuple[AskedTrack, ...]
    clips_moved: int


@dataclass(frozen=True)
class TidyingSummary:
    """What tidying a Reaper project changed, in numbers, to tell the user."""

    clips_moved: int
    tracks_removed: int
    folders_removed: int


def recognize_track_kind(name: str, saved_kinds: Mapping[str, TrackKind] | None = None) -> TrackKind:
    """The kind a name says ("Musique 2": Music), the user's saved kinds first; NONE when unknown."""
    kind_key = get_track_kind_key(name)
    if saved_kinds and kind_key in saved_kinds:
        return saved_kinds[kind_key]
    for kind, kind_names in _KIND_NAMES.items():
        if kind_key in kind_names:
            return kind
    return TrackKind.NONE


def get_track_kind_key(name: str) -> str:
    """How a track's kind is saved: its name folded, without its number ("Bruitages 2" → "bruitages")."""
    return _TRAILING_NUMBER.sub("", fold_text(name.strip()))


def list_project_tracks(project: ReaperProject, choices: TidyingChoices) -> tuple[ProjectTrack, ...]:
    """Every track and folder, in order, with its kind: a character's folder without its inside (packed with it)."""
    project_tracks: list[ProjectTrack] = []
    _gather_project_tracks(build_track_tree(project.tracks), 0, False, _Context(project, choices), project_tracks)
    return tuple(project_tracks)


def plan_tidying(project: ReaperProject, choices: TidyingChoices) -> TidyingPlan:
    """The project packed; the tracks to remove that carry effects, sends or automation are asked about."""
    context = _Context(project, choices)
    nodes = context.build_nodes(build_track_tree(project.tracks))
    asked_nodes: list[_TidyNode] = []
    _prune(nodes, frozenset(), asked_nodes)
    asked_tracks = tuple(
        AskedTrack(node.index, node.track.name, node.was_folder) for node in asked_nodes if node.index is not None
    )
    return TidyingPlan(project, nodes, asked_tracks, context.clips_moved)


def apply_tidying(
    plan: TidyingPlan, kept_indexes: frozenset[int] = frozenset()
) -> tuple[ReaperProject, TidyingSummary]:
    """The tidied project, keeping the asked tracks in `kept_indexes`, and what changed."""
    flat_nodes = flatten_tree(_prune(plan.nodes, kept_indexes, []), lambda node: node.children)
    tracks = rebuild_tracks([(node.index, node.track, depth_change) for node, depth_change in flat_nodes])
    kept_old_indexes = {node.index for node, _depth in flat_nodes if node.index is not None}
    removed_indexes = [index for index in range(len(plan.project.tracks)) if index not in kept_old_indexes]
    folders_removed = sum(plan.project.tracks[index].depth_change > 0 for index in removed_indexes)
    summary = TidyingSummary(plan.clips_moved, len(removed_indexes) - folders_removed, folders_removed)
    return replace(plan.project, tracks=tracks), summary


def find_characters_folder(project: ReaperProject, nodes: Sequence[TrackNode] | None = None) -> TrackNode | None:
    """The project's folder holding the characters' folders ("Characters", "Personnages"…), at any depth (a Places
    folder may hold it), or None."""
    for node in build_track_tree(project.tracks) if nodes is None else nodes:
        name = project.tracks[node.index].name
        if node.children and fold_text(name.strip()) in _CHARACTERS_FOLDER_NAMES:
            return node
        found = find_characters_folder(project, node.children)
        if found is not None:
            return found
    return None


def build_backup_path(project_folder: Path, episode_id: str, reaper_project_path: Path, moment: datetime) -> Path:
    """Where a Reaper project is copied before it is tidied: the Easy Saga project's backups of the episode."""
    backup_name = f"{reaper_project_path.stem} {format_file_date(moment)}{reaper_project_path.suffix}"
    return project_folder / REAPER_BACKUPS_FOLDER_NAME / episode_id / backup_name


def choose_tidied_project_path(reaper_project_path: Path) -> Path:
    """The new project written next to the original: "<name> tidied.rpp" ("<name> tidied 2.rpp" if taken)."""
    wished_name = f"{reaper_project_path.stem}{_TIDIED_SUFFIX}{reaper_project_path.suffix}"
    return find_free_path(reaper_project_path.with_name(wished_name))


class _Context:
    """The project being tidied and the choices: decides what each folder is and packs it."""

    def __init__(self, project: ReaperProject, choices: TidyingChoices) -> None:
        self.project = project
        self.choices = choices
        self.clips_moved = 0
        character_names = [
            name for character in choices.characters for name in (character.name, *character.script_names)
        ]
        self._character_names_pattern = build_whole_word_pattern([*character_names, *choices.speakers])
        self._take_folder_names = {*_TAKE_FOLDER_NAMES, *(fold_text(name) for name in choices.take_folder_names)}
        folder_names = (fold_text(name.strip()) for name in choices.characters_folder_names)
        self._characters_folder_names = {*_CHARACTERS_FOLDER_NAMES, *folder_names}
        self._send_sources = {source for track in project.tracks for source in track.receive_sources}

    def recognize(self, tree_node: TrackNode, is_in_characters_folder: bool) -> tuple[TrackKind, FoundBy]:
        """The kind of a track or folder and how it was found (see the module's docstring for the order)."""
        is_folder = bool(tree_node.children)
        name = self.project.tracks[tree_node.index].name
        given_kinds = (
            (self.choices.kinds_by_index.get(tree_node.index), FoundBy.CHOSEN),
            (self.choices.saved_kinds.get(get_track_kind_key(name)), FoundBy.SAVED),
        )
        for given_kind, found_by in given_kinds:
            if given_kind is not None and (given_kind != TrackKind.CHARACTER or is_folder):
                return given_kind, found_by
        if is_folder and not self._is_montage_folder(name) and self._character_names_pattern.search(name):
            return TrackKind.CHARACTER, FoundBy.NAME
        kind = recognize_track_kind(name)
        if kind != TrackKind.NONE:
            return kind, FoundBy.NAME
        if is_folder and is_in_characters_folder and not self._is_montage_folder(name):
            return TrackKind.CHARACTER, FoundBy.CHARACTERS_FOLDER
        return TrackKind.NONE, FoundBy.NONE

    def is_characters_folder(self, tree_node: TrackNode) -> bool:
        """True when the track is the folder of the characters (by its name, any case or accent)."""
        name = self.project.tracks[tree_node.index].name
        return bool(tree_node.children) and fold_text(name.strip()) in self._characters_folder_names

    def build_nodes(
        self, tree_nodes: tuple[TrackNode, ...], is_in_characters_folder: bool = False
    ) -> tuple[_TidyNode, ...]:
        """The tracks as they will be: characters and the kinds to tidy packed, the others as they were."""
        nodes: list[_TidyNode] = []
        packed_track_groups: dict[TrackKind, list[int]] = {}
        for tree_node in tree_nodes:
            kind, _found_by = self.recognize(tree_node, is_in_characters_folder)
            if kind == TrackKind.CHARACTER or (tree_node.children and kind in self.choices.kinds_to_tidy):
                nodes.append(self.pack_folder(tree_node, self.project.tracks[tree_node.index].name))
            elif not tree_node.children and kind in self.choices.kinds_to_tidy:
                packed_track_groups.setdefault(kind, []).append(tree_node.index)
            else:
                children = self.build_nodes(tree_node.children, self.is_characters_folder(tree_node))
                nodes.append(self.keep(tree_node.index, children, was_folder=bool(tree_node.children)))
        for track_indexes in packed_track_groups.values():
            first_name = self.project.tracks[track_indexes[0]].name
            prefix = _TRAILING_NUMBER.sub("", first_name) or first_name
            nodes.extend(self.pack_tracks(track_indexes, prefix))
        return tuple(nodes)

    def pack_folder(self, tree_node: TrackNode, prefix: str) -> _TidyNode:
        """A folder packed: its tracks and its take folders' tracks on the fewest tracks; its other folders packed
        on their own; the take folders left empty."""
        track_indexes: list[int] = []
        emptied_folders: list[_TidyNode] = []
        sub_folders: list[_TidyNode] = []
        for child in tree_node.children:
            child_name = self.project.tracks[child.index].name
            if not child.children:
                track_indexes.append(child.index)
            elif fold_text(child_name.strip()) in self._take_folder_names:
                track_indexes.extend(_list_plain_track_indexes(child))
                emptied_folders.extend(self.keep(index, (), was_folder=True) for index in _list_folder_indexes(child))
            else:
                sub_folders.append(self.pack_folder(child, f"{prefix} {child_name}"))
        packed_tracks = self.pack_tracks(track_indexes, prefix)
        children = (*_sort_leftovers_last(packed_tracks), *sub_folders, *emptied_folders)
        return self.keep(tree_node.index, children, was_folder=True)

    def pack_tracks(self, track_indexes: list[int], prefix: str) -> list[_TidyNode]:
        """The clips of these tracks on the fewest of them, renamed and heard; the tracks left over, emptied."""
        lanes = _pack_blocks(self._list_blocks(track_indexes))
        nodes = []
        for lane_number, lane_items in enumerate(lanes):
            track_index = track_indexes[lane_number] if lane_number < len(track_indexes) else None
            base_track = self.project.tracks[track_index] if track_index is not None else build_empty_track(prefix)
            self.clips_moved += sum(source_index != track_index for source_index, _item in lane_items)
            items = tuple(sorted((item for _source, item in lane_items), key=lambda item: item.position))
            track = replace(base_track, items=items).with_name(f"{prefix} {lane_number + 1}").with_unmuted()
            nodes.append(_TidyNode(track_index, track, has_extras=self._has_extras(track_index)))
        for track_index in track_indexes[len(lanes) :]:
            empty_track = replace(self.project.tracks[track_index], items=())
            nodes.append(
                _TidyNode(track_index, empty_track, is_leftover=True, has_extras=self._has_extras(track_index))
            )
        return nodes

    def _is_montage_folder(self, name: str) -> bool:
        """A take folder or a Characters folder: never a character's, whatever names it holds."""
        folded_name = fold_text(name.strip())
        return folded_name in self._take_folder_names or folded_name in self._characters_folder_names

    def keep(self, index: int, children: tuple[_TidyNode, ...], was_folder: bool) -> _TidyNode:
        """The track kept as it is, with its tidied children."""
        return _TidyNode(index, self.project.tracks[index], children, was_folder, has_extras=self._has_extras(index))

    def _has_extras(self, track_index: int | None) -> bool:
        if track_index is None:
            return False
        return track_index in self._send_sources or self.project.tracks[track_index].has_own_extras

    def _list_blocks(self, track_indexes: list[int]) -> list[list[tuple[int, ReaperItem]]]:
        """The clips of each track, those overlapping on it (a crossfade) in one block, every block in time order."""
        blocks: list[list[tuple[int, ReaperItem]]] = []
        for track_order, track_index in enumerate(track_indexes):
            track_blocks: list[list[tuple[int, ReaperItem]]] = []
            for item in sorted(self.project.tracks[track_index].items, key=lambda item: item.position):
                if track_blocks and item.position < _get_block_end(track_blocks[-1]) - _TIME_TOLERANCE_SECONDS:
                    track_blocks[-1].append((track_index, item))
                else:
                    track_blocks.append([(track_index, item)])
            blocks.extend(track_blocks)
        order_of = {track_index: track_order for track_order, track_index in enumerate(track_indexes)}
        return sorted(blocks, key=lambda block: (block[0][1].position, order_of[block[0][0]]))


def _pack_blocks(blocks: list[list[tuple[int, ReaperItem]]]) -> list[list[tuple[int, ReaperItem]]]:
    """Each block (in time order) on the lowest lane free at its start: the fewest lanes."""
    lanes: list[list[tuple[int, ReaperItem]]] = []
    lane_ends: list[float] = []
    for block in blocks:
        block_start = block[0][1].position
        free_lane = next(
            (number for number, lane_end in enumerate(lane_ends) if lane_end <= block_start + _TIME_TOLERANCE_SECONDS),
            None,
        )
        if free_lane is None:
            lanes.append([])
            lane_ends.append(0.0)
            free_lane = len(lanes) - 1
        lanes[free_lane].extend(block)
        lane_ends[free_lane] = _get_block_end(block)
    return lanes


def _get_block_end(block: list[tuple[int, ReaperItem]]) -> float:
    return max(item.end for _source, item in block)


def _sort_leftovers_last(nodes: list[_TidyNode]) -> list[_TidyNode]:
    return sorted(nodes, key=lambda node: node.is_leftover)


def _prune(
    nodes: tuple[_TidyNode, ...], kept_indexes: frozenset[int], asked_nodes: list[_TidyNode]
) -> tuple[_TidyNode, ...]:
    """The nodes without the tracks left over and the folders left empty; one that carries extras is added to
    `asked_nodes` and stays when it is in `kept_indexes`."""
    kept_nodes = []
    for node in nodes:
        children = _prune(node.children, kept_indexes, asked_nodes)
        is_removable = node.is_leftover or (node.was_folder and not children)
        if is_removable and node.has_extras:
            asked_nodes.append(node)
        if is_removable and not (node.has_extras and node.index in kept_indexes):
            continue
        kept_nodes.append(replace(node, children=children))
    return tuple(kept_nodes)


def _gather_project_tracks(
    tree_nodes: tuple[TrackNode, ...],
    depth: int,
    is_in_characters_folder: bool,
    context: _Context,
    project_tracks: list[ProjectTrack],
) -> None:
    for tree_node in tree_nodes:
        kind, found_by = context.recognize(tree_node, is_in_characters_folder)
        name = context.project.tracks[tree_node.index].name
        project_tracks.append(ProjectTrack(tree_node.index, name, depth, bool(tree_node.children), kind, found_by))
        if kind != TrackKind.CHARACTER:
            is_characters_folder = context.is_characters_folder(tree_node)
            _gather_project_tracks(tree_node.children, depth + 1, is_characters_folder, context, project_tracks)


def _list_plain_track_indexes(tree_node: TrackNode) -> list[int]:
    """The tracks (not folders) inside a folder, at any depth, in order."""
    indexes = []
    for child in tree_node.children:
        indexes.extend(_list_plain_track_indexes(child) if child.children else [child.index])
    return indexes


def _list_folder_indexes(tree_node: TrackNode) -> list[int]:
    """The folder and the folders inside it."""
    indexes = [tree_node.index]
    for child in tree_node.children:
        if child.children:
            indexes.extend(_list_folder_indexes(child))
    return indexes
