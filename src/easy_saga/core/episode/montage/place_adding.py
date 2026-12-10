"""Edit and Mix ▸ Ongoing ▸ Add places: a project being edited gets the script's places.

Where each place is heard comes from the project's clips (`place_automation.list_project_place_slots`), as Move the
places' automation finds it. The new tracks are Before's (`montage_places.build_places_folder`, written by
`reaper_project.write_montage_tracks`), their sends pointing to the project's Characters folder; they are put in the
project's tree and every track renumbered (`reaper_project_reading.rebuild_tracks`). The user maps their own place
tracks first (`propose_place_tracks`: by name), then chooses (`PlaceTracksChoice`):
- no place track, or ONE_TRACK: one track with every place in a container, its bypass automated (Before's
  `PlacesLayout.ONE_TRACK`): a Places folder around the Characters folder, or a Places track receiving a send from it.
  A mapped track's effects (their settings kept) become its place's container; a place without a track gets the plugins
  of Edit and Mix ▸ Places. The old place tracks the user chose to remove go (a folder's tracks stay);
- BYPASS_PER_EFFECT: each effect of a mapped track switches on in its place (a container: `0:bypass`; a plain effect:
  `:bypass` with no number, if Reaper reads it, else left out and said); the places without a track get a track each
  (Before's `PlacesLayout.TRACK_PER_PLACE`, routed as the user chose). When the user's place tracks already have
  automation, they chose what the places do (`UserAutomationChoice`): every place by the script only after the last
  point of any of it (a parameter, a bypass, a volume, a send); their bypass automation kept and the others by the
  script; their bypass automation alone deciding in its window (every other place bypassed there); or theirs
  overwritten. Their windows are cut out of the places' times (`place_ranges.cut_place_ranges`), the new tracks'
  included;
- SENDS_BY_USER: the user automates their tracks' sends; only the places without a track get one.
With `PlaceAddingRequest.is_folder` (Before's layout is a folder one), the new tracks are folder tracks, each holding
an empty ambiance track for the user's clips (`PlacesLayout.is_folder`). A user's place folder is a track like any
other: its own effects are the place's; a track inside it named after the same place is not proposed again.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path

from easy_saga.core.episode.montage.montage_model import (
    MontageFolder,
    MontageNames,
    MontagePlace,
    MontagePlacesOptions,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
)
from easy_saga.core.episode.montage.montage_places import build_places_folder
from easy_saga.core.episode.montage.place_automation import (
    PlaceScript,
    list_project_place_slots,
    read_bypass_points,
    set_effect_bypass,
)
from easy_saga.core.episode.montage.place_ranges import (
    PlacedSlot,
    PlaceRange,
    PlaceWindow,
    build_place_ranges,
    cut_place_ranges,
    list_place_times,
)
from easy_saga.core.episode.montage.reaper_fx_reading import list_effect_openings, read_fx_chain
from easy_saga.core.episode.montage.reaper_project import write_montage_tracks
from easy_saga.core.episode.montage.reaper_project_tidying import find_characters_folder
from easy_saga.core.episode.montage.script_places import ScriptPlace, match_place
from easy_saga.core.common.text_folding import fold_text
from easy_saga.core.reaper.reaper_envelopes import (
    CONTAINER_PARAMETER_COUNT,
    EFFECT_BYPASSED,
    EFFECT_PLAYS,
    AutomationMode,
    build_switch_points,
    find_automation_window,
    read_envelope_points,
)
from easy_saga.core.reaper.reaper_folders import flatten_tree
from easy_saga.core.reaper.reaper_fx_chain import FindPreset
from easy_saga.core.reaper.reaper_project_reading import (
    ReaperProject,
    ReaperTrack,
    TrackNode,
    build_track_tree,
    rebuild_tracks,
)

_BARE_BYPASS_PARAMETER = ""  # `<PARMENV :bypass …`: Reaper finds the bypass by its name
_NO_CLIP_FADE = 0.0  # the new tracks have no clip


class PlaceTracksChoice(Enum):
    """What the user's place tracks become."""

    BYPASS_PER_EFFECT = "bypass_per_effect"  # kept, each effect's bypass automated
    SENDS_BY_USER = "sends_by_user"  # kept as they are: the user automates their sends
    ONE_TRACK = "one_track"  # their effects moved into one track's containers


class UserAutomationChoice(Enum):
    """What the places do where the user already automated some effects' bypass."""

    AFTER_LAST = "after_last"  # before their last point only their automation; every place by the script after it
    KEEP_MINE = "keep_mine"  # their automation kept as it is; every other effect by the script
    MINE_REPLACES = "mine_replaces"  # in each of their automation's window, theirs alone; elsewhere the script
    OVERWRITE = "overwrite"  # their automation replaced by the script's


# How each choice writes an envelope the user automated.
_ENVELOPE_MODES = {
    UserAutomationChoice.AFTER_LAST: AutomationMode.AROUND,
    UserAutomationChoice.KEEP_MINE: AutomationMode.KEEP,
    UserAutomationChoice.MINE_REPLACES: AutomationMode.AROUND,
    UserAutomationChoice.OVERWRITE: AutomationMode.OVERWRITE,
}


@dataclass(frozen=True)
class PlaceAddingRequest:
    """What the user chose: the places (with Edit and Mix ▸ Places' plugins), their own place tracks (by track index:
    the place's key), what those become, the routing of new tracks, what to do with an effect's automation, the old
    tracks to remove (ONE_TRACK), whether a plain effect gets a bypass with no number, and whether the new tracks are
    folders."""

    places: tuple[MontagePlace, ...]
    track_places: Mapping[int, str] = field(default_factory=dict)
    choice: PlaceTracksChoice = PlaceTracksChoice.ONE_TRACK
    one_track_routing: OneTrackRouting = OneTrackRouting.AROUND_CHARACTERS
    track_routing: PlaceTrackRouting = PlaceTrackRouting.SEND_AND_VOLUME
    mode: UserAutomationChoice = UserAutomationChoice.OVERWRITE
    removed_indexes: frozenset[int] = frozenset()
    is_bare_bypass_written: bool = False
    is_folder: bool = False  # the new place tracks are folders (`PlacesLayout.is_folder`)


@dataclass(frozen=True)
class PlaceAdding:
    """The project with its places: those given a container in a new track, those whose effects were automated, and
    the effects left without automation ("Taverne ▸ ReaEQ"; a track without effects by its name)."""

    project: ReaperProject
    added_place_names: tuple[str, ...]
    automated_place_names: tuple[str, ...] = ()
    unautomated_effects: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Node:
    """A track of the new project: its index in the project (None: new), its track, its folder's tracks."""

    index: int | None
    track: ReaperTrack
    children: tuple["_Node", ...] = ()


def list_place_track_candidates(project: ReaperProject) -> list[int]:
    """The tracks that could be a place's: every track outside the Characters folder."""
    characters = find_characters_folder(project)
    voice_indexes = set(_list_indexes(characters)) if characters is not None else set()
    return [index for index in range(len(project.tracks)) if index not in voice_indexes]


def propose_place_tracks(project: ReaperProject, places: Sequence[ScriptPlace], names: MontageNames) -> dict[int, str]:
    """The place each candidate track is named after (`match_place`), by track index; the Places folder left out, and
    a track inside a folder proposed for the same place ("Taverne ambiance" in the folder "Taverne")."""
    proposed = {}
    for index in list_place_track_candidates(project):
        track_name = project.tracks[index].name
        place = match_place(track_name, places)
        if place is not None and fold_text(track_name.strip()) != fold_text(names.places):
            proposed[index] = place.key
    parents = _map_parents(build_track_tree(project.tracks))
    return {index: place_key for index, place_key in proposed.items() if proposed.get(parents[index]) != place_key}


def find_last_user_point(project: ReaperProject, track_indexes: Sequence[int]) -> float | None:
    """The time of the last point of any automation of these tracks (an effect's parameter or bypass, the track's
    volume, pan, sends…; not their clips', kept apart from `ReaperTrack.lines`); None without any (then the user has
    nothing to choose)."""
    points = [point for index in track_indexes for point in read_envelope_points(project.tracks[index].lines)]
    return max((seconds for seconds, _value in points), default=None)


def add_places(
    project: ReaperProject,
    script: PlaceScript,
    request: PlaceAddingRequest,
    names: MontageNames,
    find_preset: FindPreset | None = None,
    project_folder: Path | None = None,
) -> PlaceAdding:
    """The project with the script's places (see the module's docstring); `project_folder`: where the rushes named
    alone in the project are. Raises ValueError when the project has no Characters folder (nothing to send)."""
    characters = find_characters_folder(project)
    if characters is None:
        raise ValueError("The project has no Characters folder.")
    slots = list_project_place_slots(project, script, project_folder)
    if not request.track_places or request.choice == PlaceTracksChoice.ONE_TRACK:
        return _add_one_track(project, characters, slots, script, request, names, find_preset)
    automated_names: tuple[str, ...] = ()
    unautomated: tuple[str, ...] = ()
    ranges = build_place_ranges(slots, script.place_lines)
    if request.choice == PlaceTracksChoice.BYPASS_PER_EFFECT:
        cut_windows, kept_window = _choose_user_windows(project, request)
        ranges = cut_place_ranges(ranges, cut_windows)
        project, automated_names, unautomated = _automate_effects(project, ranges, request, kept_window)
    mapped_keys = set(request.track_places.values())
    missing = tuple(place for place in request.places if place.key not in mapped_keys)
    project = _add_track_per_place(project, characters, ranges, script, missing, request, names, find_preset)
    return PlaceAdding(project, tuple(place.name for place in missing), automated_names, unautomated)


def _add_one_track(
    project: ReaperProject,
    characters: TrackNode,
    slots: Sequence[PlacedSlot],
    script: PlaceScript,
    request: PlaceAddingRequest,
    names: MontageNames,
    find_preset: FindPreset | None,
) -> PlaceAdding:
    """One track with every place in a container: a mapped place with its tracks' effects, the others with theirs."""
    places = tuple(_take_track_plugins(project, place, request.track_places) for place in request.places)
    layout = PlacesLayout.build(is_one_track=True, is_folder=request.is_folder)
    options = MontagePlacesOptions(places, script.place_lines, layout, one_track_routing=request.one_track_routing)
    characters_name = project.tracks[characters.index].name
    places_folder = build_places_folder(MontageFolder(characters_name), slots, options, names)
    nodes = _remove_nodes(_read_nodes(project), request.removed_indexes)
    if request.one_track_routing == OneTrackRouting.AROUND_CHARACTERS:
        # The folder and its own tracks are written: the project's own Characters folder goes inside it, first.
        folder_only = MontageFolder(places_folder.name, containers=places_folder.containers)
        places_track = ReaperTrack(tuple(write_montage_tracks([folder_only], _NO_CLIP_FADE, find_preset)[0]))
        own_tracks = _read_new_nodes(write_montage_tracks(places_folder.tracks, _NO_CLIP_FADE, find_preset))
        nodes = _wrap_node(nodes, characters.index, places_track, own_tracks)
    else:
        new_tracks = write_montage_tracks(
            [places_folder], _NO_CLIP_FADE, find_preset, {characters_name: characters.index}
        )
        nodes = (*nodes, *_read_new_nodes(new_tracks))
    return PlaceAdding(_rebuild(project, nodes), tuple(place.name for place in places))


def _add_track_per_place(
    project: ReaperProject,
    characters: TrackNode,
    ranges: Sequence[PlaceRange],
    script: PlaceScript,
    places: tuple[MontagePlace, ...],
    request: PlaceAddingRequest,
    names: MontageNames,
    find_preset: FindPreset | None,
) -> ReaperProject:
    """The project with a Places folder at its end, a track per place given (none given: unchanged)."""
    if not places:
        return project
    layout = PlacesLayout.build(is_one_track=False, is_folder=request.is_folder)
    options = MontagePlacesOptions(places, script.place_lines, layout, track_routing=request.track_routing)
    characters_name = project.tracks[characters.index].name
    places_folder = build_places_folder(MontageFolder(characters_name), (), options, names, ranges)
    new_tracks = write_montage_tracks([places_folder], _NO_CLIP_FADE, find_preset, {characters_name: characters.index})
    return _rebuild(project, (*_read_nodes(project), *_read_new_nodes(new_tracks)))


def _choose_user_windows(
    project: ReaperProject, request: PlaceAddingRequest
) -> tuple[list[PlaceWindow], tuple[float, float] | None]:
    """The windows cut out of the places' times, as the user chose, and the window kept in each of their envelopes
    (None: its own, `find_automation_window`)."""
    last_seconds = find_last_user_point(project, list(request.track_places))
    if request.mode == UserAutomationChoice.AFTER_LAST and last_seconds is not None:
        return [PlaceWindow("", 0.0, last_seconds)], (0.0, last_seconds)  # "": every place cut before it
    if request.mode == UserAutomationChoice.MINE_REPLACES:
        return _list_user_windows(project, request.track_places), None
    return [], None


def _list_user_windows(project: ReaperProject, track_places: Mapping[int, str]) -> list[PlaceWindow]:
    """A window per effect of these tracks whose bypass the user automated, for its track's place."""
    windows = []
    for index, place_key in sorted(track_places.items()):
        track = project.tracks[index]
        for opening in list_effect_openings(track):
            points = read_bypass_points(track.lines, opening.line_index)
            if points:
                windows.append(PlaceWindow(place_key, *find_automation_window(points)))
    return windows


def _automate_effects(
    project: ReaperProject,
    ranges: Sequence[PlaceRange],
    request: PlaceAddingRequest,
    kept_window: tuple[float, float] | None,
) -> tuple[ReaperProject, tuple[str, ...], tuple[str, ...]]:
    """Each effect of the mapped tracks switched on in its track's place (an automated one as the user chose, keeping
    `kept_window`); the places automated, the effects not."""
    tracks = list(project.tracks)
    automated_keys: set[str] = set()
    unautomated: list[str] = []
    plain_parameter = _BARE_BYPASS_PARAMETER if request.is_bare_bypass_written else None
    envelope_mode = _ENVELOPE_MODES[request.mode]
    for index, place_key in sorted(request.track_places.items()):
        track = tracks[index]
        points = build_switch_points(list_place_times(ranges, place_key), EFFECT_PLAYS, EFFECT_BYPASSED)
        openings = list_effect_openings(track)
        if not openings:
            unautomated.append(track.name)
            continue
        lines = list(track.lines)
        left_out = []
        for opening in reversed(openings):  # from the end: the lines before stay where they are
            parameter = CONTAINER_PARAMETER_COUNT if opening.is_container else plain_parameter
            lines, is_set = set_effect_bypass(
                lines, opening.line_index, opening.name, points, envelope_mode, parameter, kept_window
            )
            if is_set:
                automated_keys.add(place_key)
            else:
                left_out.append(f"{track.name} ▸ {opening.name}")
        unautomated.extend(reversed(left_out))
        tracks[index] = replace(track, lines=tuple(lines))
    automated_names = tuple(place.name for place in request.places if place.key in automated_keys)
    return replace(project, tracks=tuple(tracks)), automated_names, tuple(unautomated)


def _take_track_plugins(project: ReaperProject, place: MontagePlace, track_places: Mapping[int, str]) -> MontagePlace:
    """The place with its tracks' effects (a container's plugins among them), when the user has tracks for it."""
    track_indexes = sorted(index for index, place_key in track_places.items() if place_key == place.key)
    if not track_indexes:
        return place
    plugins = []
    for index in track_indexes:
        track_plugins, _skipped_count = read_fx_chain(project.tracks[index].list_fx_chain_lines())
        plugins.extend(track_plugins)
    return replace(place, plugins=tuple(plugins))


def _read_nodes(project: ReaperProject, tree_nodes: Sequence[TrackNode] | None = None) -> tuple[_Node, ...]:
    tree_nodes = build_track_tree(project.tracks) if tree_nodes is None else tree_nodes
    return tuple(
        _Node(node.index, project.tracks[node.index], _read_nodes(project, node.children)) for node in tree_nodes
    )


def _read_new_nodes(track_lines: Sequence[Sequence[str]]) -> tuple[_Node, ...]:
    """New tracks (their lines as written, folders by their ISBUS) as nodes."""
    new_project = ReaperProject((), tuple(ReaperTrack(tuple(lines)) for lines in track_lines), ())
    return tuple(_forget_index(node) for node in _read_nodes(new_project))


def _forget_index(node: _Node) -> _Node:
    """The node as a new track (its index was in the new tracks' list, not in the project)."""
    return _Node(None, node.track, tuple(_forget_index(child) for child in node.children))


def _wrap_node(
    nodes: Sequence[_Node], index: int, folder_track: ReaperTrack, other_children: Sequence[_Node] = ()
) -> tuple[_Node, ...]:
    """The tree with the track at `index` inside a new folder, before the folder's `other_children`."""
    wrapped = []
    for node in nodes:
        if node.index == index:
            wrapped.append(_Node(None, folder_track, (node, *other_children)))
        else:
            wrapped.append(replace(node, children=_wrap_node(node.children, index, folder_track, other_children)))
    return tuple(wrapped)


def _remove_nodes(nodes: Sequence[_Node], removed_indexes: frozenset[int]) -> tuple[_Node, ...]:
    """The tree without these tracks; a removed folder's tracks take its place."""
    kept: list[_Node] = []
    for node in nodes:
        children = _remove_nodes(node.children, removed_indexes)
        if node.index in removed_indexes:
            kept.extend(children)
        else:
            kept.append(replace(node, children=children))
    return tuple(kept)


def _rebuild(project: ReaperProject, nodes: Sequence[_Node]) -> ReaperProject:
    flat_nodes = flatten_tree(nodes, lambda node: node.children)
    return replace(project, tracks=rebuild_tracks([(node.index, node.track, depth) for node, depth in flat_nodes]))


def _map_parents(nodes: Sequence[TrackNode], parent_index: int | None = None) -> dict[int, int | None]:
    """Each track's folder, by track index (None at the top)."""
    parents: dict[int, int | None] = {}
    for node in nodes:
        parents[node.index] = parent_index
        parents.update(_map_parents(node.children, node.index))
    return parents


def _list_indexes(node: TrackNode) -> list[int]:
    indexes = [node.index]
    for child in node.children:
        indexes.extend(_list_indexes(child))
    return indexes
