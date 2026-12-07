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
    if places_options.layout == PlacesLayout.ONE_TRACK:
        if places_options.one_track_routing == OneTrackRouting.AROUND_CHARACTERS:
            return MontageFolder(names.places, folders=(characters_folder,), containers=containers)
        places_track = MontageTrack(
            names.places, (), containers=containers, receives=(MontageReceive(characters_folder.name),)
        )
        return MontageFolder(names.places, tracks=(places_track,))
    place_tracks = tuple(
        MontageTrack(
            place.name,
            (),
            containers=(container,),
            receives=_build_receives(characters_folder.name, place, ranges, places_options.track_routing),
        )
        for place, container in zip(places_options.places, containers, strict=True)
    )
    return MontageFolder(names.places, tracks=place_tracks)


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
