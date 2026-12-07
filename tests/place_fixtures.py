"""A montage with two places (Taverne then Forêt) written as Generate writes it, and the user's edit in Reaper."""

from easy_saga.core.episode.montage.montage_model import (
    MontageClip,
    MontageFolder,
    MontageNames,
    MontagePlace,
    MontagePlacesOptions,
    MontagePlan,
    MontageTrack,
    OneTrackRouting,
    PlacesLayout,
)
from easy_saga.core.episode.montage.montage_places import build_places_folder
from easy_saga.core.episode.montage.place_automation import PlaceScript
from easy_saga.core.episode.montage.place_ranges import PlacedSlot
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.episode.montage.script_places import PlaceLines, ScriptPlace
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

DIALOGS = (DialogLine(2, "JOE", "SCENE 1", "Où étais-tu ?"), DialogLine(6, "JOE", "SCENE 1", "Pour rien."))
PLACE_LINES = PlaceLines({1: "taverne", 5: "foret"}, (0,))
SCRIPT_PLACES = (ScriptPlace("taverne", "Taverne", (1,)), ScriptPlace("foret", "Forêt", (5,)))
SCRIPT = PlaceScript(SCRIPT_PLACES, PLACE_LINES, DIALOGS, ())


def generate_places_project(layout=PlacesLayout.TRACK_PER_PLACE) -> str:
    """Taverne's dialog from 0 to 2 s, Forêt's from 2.5 to 4 s, as Generate writes them."""
    characters = _build_characters()
    places = tuple(MontagePlace(place.key, place.name) for place in SCRIPT_PLACES)
    options = MontagePlacesOptions(places, PLACE_LINES, layout, OneTrackRouting.AROUND_CHARACTERS)
    slots = [PlacedSlot(2, 0.0, 2.0), PlacedSlot(6, 2.5, 4.0)]
    places_folder = build_places_folder(characters, slots, options, MontageNames())
    return write_reaper_project(MontagePlan(characters, places_folder=places_folder))


def generate_project_without_places(*user_tracks: MontageFolder) -> str:
    """The same clips without places; the user's own tracks (folders without tracks are written as tracks) after
    the Characters folder, in an "Ambiances" folder."""
    ambiances = MontageFolder("Ambiances", folders=user_tracks) if user_tracks else None
    return write_reaper_project(MontagePlan(_build_characters(), sound_design_folder=ambiances))


def _build_characters() -> MontageFolder:
    """Taverne's dialog from 0 to 2 s, Forêt's from 2.5 to 4 s."""
    clips = (
        MontageClip("/joe.wav", 0.0, 2.0, 0.0, 0.0, "Good: Où étais-tu ?"),
        MontageClip("/joe.wav", 5.0, 1.5, 2.5, 0.0, "Good: Pour rien."),
    )
    return MontageFolder("Characters", folders=(MontageFolder("Joe", tracks=(MontageTrack("Joe 1", clips),)),))


def swap_the_clips(project_text: str) -> str:
    """The user puts Forêt's dialog first (0 s) and Taverne's after it (3 s)."""
    return (
        project_text.replace("POSITION 2.5", "POSITION 0.25")
        .replace("POSITION 0\n", "POSITION 3\n")
        .replace("POSITION 0.25", "POSITION 0")
    )
