"""The montage's clip margin, fades, sound design, kinds of take placed, takes layout and colors: set in Settings ▸
General, read by the Montage tab when it builds a montage (the sound design and the colors are also set in the tab
itself: one value, shown in both; the kinds and the layout in the tab only).

Also how Edit and Mix ▸ Ongoing tidies a Reaper project: the original edited or a new one written (also in the
settings), and the kinds of tracks tidied with the characters (in the tab only).

The places (Before ▸ Places and Settings ▸ Edit and Mix): whether they are added, and how they are laid out
and reached by the voices; a layout or routing never chosen reads None: the app asks it the first time it is needed
(`montage_places_choices.ask_places_choices`), then remembers it."""

from dataclasses import fields, replace
from enum import Enum
from typing import TypeVar

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.montage_model import (
    DEFAULT_CLIP_FADE_SECONDS,
    MontageColors,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
    TakesLayout,
)
from easy_saga.core.episode.montage.reaper_project_tidying import TrackKind
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.take_colors import TakeColorFeature, read_take_color, save_take_color

MONTAGE_CLIP_MARGIN_SETTING = "montage/clip_margin_seconds"
MONTAGE_CLIP_FADE_SETTING = "montage/clip_fade_seconds"
MONTAGE_ADD_SOUND_DESIGN_SETTING = "montage/add_sound_design"
MONTAGE_TAKES_LAYOUT_SETTING = "montage/takes_layout"
MONTAGE_PLUGINS_ON_FOLDERS_SETTING = "montage/plugins_on_folders"
MONTAGE_REUSE_PLUGINS_SETTING = "montage/reuse_plugins"
_OLD_FOLDER_PER_TAKE_KIND_SETTING = "montage/folder_per_take_kind"  # before the layouts: a bool
MONTAGE_TIDY_CREATES_NEW_PROJECT_SETTING = "montage/tidy_creates_new_project"
MONTAGE_ADD_PLACES_SETTING = "montage/add_places"
MONTAGE_PLACES_LAYOUT_SETTING = "montage/places_layout"
MONTAGE_ONE_TRACK_ROUTING_SETTING = "montage/places_one_track_routing"
MONTAGE_PLACE_TRACK_ROUTING_SETTING = "montage/places_track_routing"
_Choice = TypeVar("_Choice", bound=Enum)
_MONTAGE_TIDIED_KINDS_GROUP = "montage/tidy/"  # + a TrackKind's value ("music"…)
_MONTAGE_COLORS_GROUP = "montage/colors/"  # + a field of MontageColors ("character_folder"…)
_MONTAGE_INCLUDED_KINDS_GROUP = "montage/include_"  # + a TakeKind's value ("good"…)
# The take kinds, in the order the Before tab shows them, and their field of MontageColors.
MONTAGE_COLOR_NAMES_BY_KIND = {
    TakeKind.GOOD: "good_track",
    TakeKind.BAD: "bad_track",
    TakeKind.IMPROVISATION: "improvisation_track",
    TakeKind.NOT_A_TAKE: "not_a_take_clip",
    TakeKind.OUTTAKE: "outtake_clip",
    TakeKind.BLOOPER: "blooper_clip",
}
_TAKE_KINDS_BY_COLOR_NAME = {color_name: take_kind for take_kind, color_name in MONTAGE_COLOR_NAMES_BY_KIND.items()}
# Placed until the user unchecks them; the others (placed only with a track per rush) until the user checks them.
_KINDS_INCLUDED_AT_FIRST = frozenset({TakeKind.GOOD, TakeKind.BAD, TakeKind.IMPROVISATION})


def read_clip_margin_seconds() -> float:
    """The margin added before and after every clip of the montage (0 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_MARGIN_SETTING, 0.0, float)


def save_clip_margin_seconds(margin_seconds: float) -> None:
    """Save the margin kept around each clip of the montage."""
    QSettings().setValue(MONTAGE_CLIP_MARGIN_SETTING, margin_seconds)


def read_clip_fade_seconds() -> float:
    """The fade in and fade out of every clip of the montage (0.25 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_FADE_SETTING, DEFAULT_CLIP_FADE_SECONDS, float)


def save_clip_fade_seconds(fade_seconds: float) -> None:
    """Save the fades of the montage's clips."""
    QSettings().setValue(MONTAGE_CLIP_FADE_SETTING, fade_seconds)


def read_is_sound_design_added() -> bool:
    """Whether the montage gets the episode's sound design (on until the user turns it off, here or in the tab)."""
    return QSettings().value(MONTAGE_ADD_SOUND_DESIGN_SETTING, True, bool)


def save_is_sound_design_added(is_added: bool) -> None:
    """Save whether the montage gets the sound design."""
    QSettings().setValue(MONTAGE_ADD_SOUND_DESIGN_SETTING, is_added)


def read_is_take_kind_included(take_kind: TakeKind) -> bool:
    """Whether the montage places the clips of this kind (good, bad and improvisation at first, not the others)."""
    is_included_at_first = take_kind in _KINDS_INCLUDED_AT_FIRST
    return QSettings().value(_MONTAGE_INCLUDED_KINDS_GROUP + take_kind.value, is_included_at_first, bool)


def save_is_take_kind_included(take_kind: TakeKind, is_included: bool) -> None:
    """Save whether the takes of that kind go into the montage."""
    QSettings().setValue(_MONTAGE_INCLUDED_KINDS_GROUP + take_kind.value, is_included)


def read_is_plugins_on_folders() -> bool:
    """Whether the montage puts each character's (and setup's) plugins on its folder track (on until unchecked)."""
    return QSettings().value(MONTAGE_PLUGINS_ON_FOLDERS_SETTING, True, bool)


def save_is_plugins_on_folders(is_on_folders: bool) -> None:
    """Save whether the plugin chains go on the folders rather than on each track."""
    QSettings().setValue(MONTAGE_PLUGINS_ON_FOLDERS_SETTING, is_on_folders)


def read_is_plugins_reused() -> bool:
    """Whether a character (or setup) without plugins of its own in an episode uses those of the closest earlier
    episode (on until the user turns it off in Settings ▸ Edit and Mix)."""
    return QSettings().value(MONTAGE_REUSE_PLUGINS_SETTING, True, bool)


def save_is_plugins_reused(is_reused: bool) -> None:
    """Save whether the plugin chains of the last montage are used again."""
    QSettings().setValue(MONTAGE_REUSE_PLUGINS_SETTING, is_reused)


def read_takes_layout() -> TakesLayout:
    """How the montage lays out each character's takes (a folder per kind until the user chooses another layout; a
    choice saved before the layouts existed, plain tracks, is kept)."""
    saved_value = QSettings().value(MONTAGE_TAKES_LAYOUT_SETTING, "", str)
    if saved_value in {layout.value for layout in TakesLayout}:
        return TakesLayout(saved_value)
    if not QSettings().value(_OLD_FOLDER_PER_TAKE_KIND_SETTING, True, bool):
        return TakesLayout.COLORED_CLIPS
    return TakesLayout.FOLDER_PER_KIND


def save_takes_layout(takes_layout: TakesLayout) -> None:
    """Save how the takes are laid out on the tracks."""
    QSettings().setValue(MONTAGE_TAKES_LAYOUT_SETTING, takes_layout.value)


def read_montage_colors() -> MontageColors:
    """The colors of the montage's tracks and folders: the user's, else the yellows and greens of `MontageColors`. The
    take kinds' colors are the take colors (`take_colors.py`: shared with Rushes, or the Montage's own)."""
    default_colors = MontageColors()
    saved_colors = {
        color_field.name: QSettings().value(
            _MONTAGE_COLORS_GROUP + color_field.name, getattr(default_colors, color_field.name), str
        )
        for color_field in fields(MontageColors)
        if color_field.name not in _TAKE_KINDS_BY_COLOR_NAME
    }
    take_colors = {
        color_name: read_take_color(take_kind, TakeColorFeature.MONTAGE)
        for color_name, take_kind in _TAKE_KINDS_BY_COLOR_NAME.items()
    }
    return replace(default_colors, **saved_colors, **take_colors)


def save_montage_color(color_name: str, color: str) -> None:
    """Save one color: `color_name` is a field of `MontageColors` ("good_track"…), `color` is "#rrggbb". A take
    kind's color is saved as a take color."""
    if color_name in _TAKE_KINDS_BY_COLOR_NAME:
        save_take_color(_TAKE_KINDS_BY_COLOR_NAME[color_name], color, TakeColorFeature.MONTAGE)
    else:
        QSettings().setValue(_MONTAGE_COLORS_GROUP + color_name, color)


def read_is_new_project_created_when_tidying() -> bool:
    """Whether tidying a Reaper project writes a new one beside it (off until the user chooses: the original is
    edited, after its backup)."""
    return QSettings().value(MONTAGE_TIDY_CREATES_NEW_PROJECT_SETTING, False, bool)


def save_is_new_project_created_when_tidying(is_created: bool) -> None:
    """Save whether tidying writes a new Reaper project rather than changing the open one."""
    QSettings().setValue(MONTAGE_TIDY_CREATES_NEW_PROJECT_SETTING, is_created)


def read_is_kind_tidied(kind: TrackKind) -> bool:
    """Whether the tracks of this kind (sound design, music, ambiance) are tidied with the characters (off at first)."""
    return QSettings().value(_MONTAGE_TIDIED_KINDS_GROUP + kind.value, False, bool)


def save_is_kind_tidied(kind: TrackKind, is_tidied: bool) -> None:
    """Save whether the tracks of that kind are tidied."""
    QSettings().setValue(_MONTAGE_TIDIED_KINDS_GROUP + kind.value, is_tidied)


def read_is_places_added() -> bool:
    """Whether the generated montage has the places (on until the user unchecks it)."""
    return QSettings().value(MONTAGE_ADD_PLACES_SETTING, True, bool)


def save_is_places_added(is_added: bool) -> None:
    """Save whether the montage gets the places."""
    QSettings().setValue(MONTAGE_ADD_PLACES_SETTING, is_added)


def read_places_layout() -> PlacesLayout | None:
    """The saved layout of the places, or None (never chosen)."""
    return _read_choice(MONTAGE_PLACES_LAYOUT_SETTING, PlacesLayout)


def save_places_layout(layout: PlacesLayout) -> None:
    """Save the layout of the places."""
    QSettings().setValue(MONTAGE_PLACES_LAYOUT_SETTING, layout.value)


def read_one_track_routing() -> OneTrackRouting | None:
    """The saved routing of one track for every place, or None (never chosen)."""
    return _read_choice(MONTAGE_ONE_TRACK_ROUTING_SETTING, OneTrackRouting)


def save_one_track_routing(routing: OneTrackRouting) -> None:
    """Save the routing of one track for every place."""
    QSettings().setValue(MONTAGE_ONE_TRACK_ROUTING_SETTING, routing.value)


def read_place_track_routing() -> PlaceTrackRouting | None:
    """The saved routing of a track per place, or None (never chosen)."""
    return _read_choice(MONTAGE_PLACE_TRACK_ROUTING_SETTING, PlaceTrackRouting)


def save_place_track_routing(routing: PlaceTrackRouting) -> None:
    """Save the routing of a track per place."""
    QSettings().setValue(MONTAGE_PLACE_TRACK_ROUTING_SETTING, routing.value)


def _read_choice(setting: str, choice_type: type[_Choice]) -> _Choice | None:
    """A saved choice, or None when never chosen (or saved by another version)."""
    saved_value = QSettings().value(setting, "", str)
    return next((choice for choice in choice_type if choice.value == saved_value), None)
