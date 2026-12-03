"""The montage's clip margin, fades, sound design, takes layout (a folder per kind or plain tracks) and colors: set in
Settings ▸ General, read by the Montage tab when it builds a montage (the sound design and the colors are also set in
the tab itself: one value, shown in both).

Also how Montage ▸ Ongoing tidies a Reaper project: the original edited or a new one written (also in the settings),
and the kinds of tracks tidied with the characters (in the tab only)."""

from dataclasses import fields, replace

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.montage_model import DEFAULT_CLIP_FADE_SECONDS, MontageColors, TakesLayout
from easy_saga.core.episode.montage.reaper_project_tidying import TrackKind
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.take_colors import TakeColorFeature, read_take_color, save_take_color

MONTAGE_CLIP_MARGIN_SETTING = "montage/clip_margin_seconds"
MONTAGE_CLIP_FADE_SETTING = "montage/clip_fade_seconds"
MONTAGE_ADD_SOUND_DESIGN_SETTING = "montage/add_sound_design"
MONTAGE_TAKES_LAYOUT_SETTING = "montage/takes_layout"
_OLD_FOLDER_PER_TAKE_KIND_SETTING = "montage/folder_per_take_kind"  # before the layouts: a bool
MONTAGE_TIDY_CREATES_NEW_PROJECT_SETTING = "montage/tidy_creates_new_project"
_MONTAGE_TIDIED_KINDS_GROUP = "montage/tidy/"  # + a TrackKind's value ("music"…)
_MONTAGE_COLORS_GROUP = "montage/colors/"  # + a field of MontageColors ("character_folder"…)
_TAKE_KINDS_BY_COLOR_NAME = {
    "good_track": TakeKind.GOOD,
    "bad_track": TakeKind.BAD,
    "improvisation_track": TakeKind.IMPROVISATION,
}


def read_clip_margin_seconds() -> float:
    """The margin added before and after every clip of the montage (0 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_MARGIN_SETTING, 0.0, float)


def save_clip_margin_seconds(margin_seconds: float) -> None:
    QSettings().setValue(MONTAGE_CLIP_MARGIN_SETTING, margin_seconds)


def read_clip_fade_seconds() -> float:
    """The fade in and fade out of every clip of the montage (0.25 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_FADE_SETTING, DEFAULT_CLIP_FADE_SECONDS, float)


def save_clip_fade_seconds(fade_seconds: float) -> None:
    QSettings().setValue(MONTAGE_CLIP_FADE_SETTING, fade_seconds)


def read_is_sound_design_added() -> bool:
    """Whether the montage gets the episode's sound design (on until the user turns it off, here or in the tab)."""
    return QSettings().value(MONTAGE_ADD_SOUND_DESIGN_SETTING, True, bool)


def save_is_sound_design_added(is_added: bool) -> None:
    QSettings().setValue(MONTAGE_ADD_SOUND_DESIGN_SETTING, is_added)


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
    QSettings().setValue(MONTAGE_TIDY_CREATES_NEW_PROJECT_SETTING, is_created)


def read_is_kind_tidied(kind: TrackKind) -> bool:
    """Whether the tracks of this kind (sound design, music, ambiance) are tidied with the characters (off at first)."""
    return QSettings().value(_MONTAGE_TIDIED_KINDS_GROUP + kind.value, False, bool)


def save_is_kind_tidied(kind: TrackKind, is_tidied: bool) -> None:
    QSettings().setValue(_MONTAGE_TIDIED_KINDS_GROUP + kind.value, is_tidied)
