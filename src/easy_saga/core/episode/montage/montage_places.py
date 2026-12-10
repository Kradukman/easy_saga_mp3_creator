"""The Places folder of a montage: each place's plugins in a container named after it, played only in that place.

Every place of the script gets a container holding its plugins (Edit and Mix ▸ Places), its bypass automated: the
effects play while the montage is in that place (`place_ranges.py`), and are bypassed elsewhere. The user chose how
(`MontagePlacesOptions`):
- a track per place (`PlacesLayout.TRACK_PER_PLACE`), named after the place, in a Places folder, each receiving a send
  from the Characters folder: heard only in its place (its volume automated with the bypass, since a bypassed effect
  still lets the voices through), or always, or no send at all (`PlaceTrackRouting`);
- one track for every place (`PlacesLayout.ONE_TRACK`), its containers one after the other: a Places folder holding the
  Characters folder (the voices go through them, `OneTrackRouting.AROUND_CHARACTERS`), or a Places track receiving a
  send from Characters (`OneTrackRouting.SEND`).
The folder layouts (`PlacesLayout.is_folder`) are the same with folder tracks in place of the place tracks: each holds
an empty "<name> ambiance" track (a Reaper folder needs a track inside), where the user adds their ambiance; the
effects, their automation and the sends stay on the folder. One folder for every place with a send is the Places folder
itself; around Characters, its ambiance track comes after Characters.
Without a Characters folder (no clip), there is no Places folder either.
"""

from collections.abc import Sequence

from easy_saga.core.episode.montage.montage_model import (
    MontageFolder,
    MontageNames,
    MontagePlace,
    MontagePlacesOptions,
    MontageReceive,
    MontageTrack,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
)
from easy_saga.core.episode.montage.place_ranges import (
    PlacedSlot,
    PlaceRange,
    build_place_ranges,
    list_place_times,
)
from easy_saga.core.reaper.reaper_envelopes import (
    EFFECT_BYPASSED,
    EFFECT_PLAYS,
    SEND_HEARD,
    SEND_SILENT,
    build_switch_points,
)
from easy_saga.core.reaper.reaper_fx_chain import ReaperContainer


def build_places_folder(
    characters_folder: MontageFolder | None,
    slots: Sequence[PlacedSlot],
    places_options: MontagePlacesOptions,
    names: MontageNames,
    ranges: Sequence[PlaceRange] | None = None,
) -> MontageFolder | None:
    """The Places folder (see the module's docstring); None without places or without voices. `ranges`: the places'
    times already known (a project being edited, the user's automation cut out), else built from the slots."""
    if characters_folder is None or not places_options.places:
        return None
    if ranges is None:
        ranges = build_place_ranges(slots, places_options.place_lines)
    containers = tuple(_build_container(place, ranges) for place in places_options.places)
    layout = places_options.layout
    if layout.is_one_track:
        return _build_one_track(characters_folder, containers, places_options.one_track_routing, layout, names)
    place_nodes = tuple(
        _build_place_node(
            place.name,
            (container,),
            _build_receives(characters_folder.name, place, ranges, places_options.track_routing),
            layout,
            names,
        )
        for place, container in zip(places_options.places, containers, strict=True)
    )
    return _build_places_holder(names.places, place_nodes)


def _build_one_track(
    characters_folder: MontageFolder,
    containers: tuple[ReaperContainer, ...],
    routing: OneTrackRouting,
    layout: PlacesLayout,
    names: MontageNames,
) -> MontageFolder:
    """Every place on one track or folder: around Characters, or receiving a send from it."""
    if routing == OneTrackRouting.AROUND_CHARACTERS:
        ambiance_tracks = (_build_ambiance_track(names.places, names),) if layout.is_folder else ()
        return MontageFolder(names.places, folders=(characters_folder,), tracks=ambiance_tracks, containers=containers)
    receives = (MontageReceive(characters_folder.name),)
    places_node = _build_place_node(names.places, containers, receives, layout, names)
    if isinstance(places_node, MontageFolder):
        return places_node  # the Places folder itself holds the containers
    return _build_places_holder(names.places, (places_node,))


def _build_place_node(
    name: str,
    containers: tuple[ReaperContainer, ...],
    receives: tuple[MontageReceive, ...],
    layout: PlacesLayout,
    names: MontageNames,
) -> MontageTrack | MontageFolder:
    """A place's track, or its folder holding an empty ambiance track (`PlacesLayout.is_folder`)."""
    if layout.is_folder:
        return MontageFolder(
            name, tracks=(_build_ambiance_track(name, names),), containers=containers, receives=receives
        )
    return MontageTrack(name, (), containers=containers, receives=receives)


def _build_places_holder(name: str, nodes: Sequence[MontageTrack | MontageFolder]) -> MontageFolder:
    """The Places folder holding these tracks or folders."""
    folders = tuple(node for node in nodes if isinstance(node, MontageFolder))
    tracks = tuple(node for node in nodes if isinstance(node, MontageTrack))
    return MontageFolder(name, folders=folders, tracks=tracks)


def _build_ambiance_track(name: str, names: MontageNames) -> MontageTrack:
    """The empty track inside a place's folder, for the user's ambiance ("Taverne ambiance")."""
    return MontageTrack(f"{name} {names.ambiance}", ())


def _build_container(place: MontagePlace, ranges: Sequence[PlaceRange]) -> ReaperContainer:
    """The place's container: its plugins, playing in the place, bypassed elsewhere."""
    bypass_points = build_switch_points(list_place_times(ranges, place.key), EFFECT_PLAYS, EFFECT_BYPASSED)
    return ReaperContainer(place.name, place.plugins, bypass_points)


def _build_receives(
    characters_name: str, place: MontagePlace, ranges: Sequence[PlaceRange], routing: PlaceTrackRouting
) -> tuple[MontageReceive, ...]:
    """The send from Characters a place's track receives: heard only in the place, always, or none."""
    if routing == PlaceTrackRouting.NO_SEND:
        return ()
    if routing == PlaceTrackRouting.SEND:
        return (MontageReceive(characters_name),)
    volume_points = build_switch_points(list_place_times(ranges, place.key), SEND_HEARD, SEND_SILENT)
    return (MontageReceive(characters_name, volume_points),)
