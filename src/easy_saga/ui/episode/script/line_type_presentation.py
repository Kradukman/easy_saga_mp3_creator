"""How each line type looks in the app: its translated name (singular and plural), its colors, its icon.

The one place for the presentation of a line type (what a type *does* is in `core/episode/script/line_types.py`).
The colors are those of the original text view, the list tabs, the margin tags and the type menus; they are theme
tokens (`type_*`), so a theme (the Accessible one) can make them more readable.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QColor, QIcon

from easy_saga.ui.common.color_icons import build_color_icon
from easy_saga.ui.common.theme.active_theme import get_theme_tokens
from easy_saga.core.episode.script.script_element_type import ScriptElementType

_COLOR_ICON_SIZE = 12


@dataclass(frozen=True)
class LineTypeStyle:
    """The theme token of its color ("" keeps the text color: `theme_tokens.ThemeTokens.type_*`), and the style of
    the original text."""

    color_token: str = ""
    is_bold: bool = False
    is_italic: bool = False


_STYLES = {
    ScriptElementType.SCENE: LineTypeStyle("type_scene", is_bold=True),
    ScriptElementType.CHARACTER: LineTypeStyle("type_character", is_bold=True),
    ScriptElementType.DIALOG: LineTypeStyle(),  # the text color
    ScriptElementType.INDICATION: LineTypeStyle("type_indication", is_italic=True),
    ScriptElementType.SOUND_DESIGN: LineTypeStyle("type_sound_design"),
    ScriptElementType.MUSIC: LineTypeStyle("type_music"),
    ScriptElementType.PLACE: LineTypeStyle("type_place"),
    ScriptElementType.NOTE: LineTypeStyle("type_note", is_italic=True),
    ScriptElementType.FRONT_MATTER: LineTypeStyle("type_note"),
    ScriptElementType.OTHER: LineTypeStyle(),
}


def get_type_name(element_type: ScriptElementType) -> str:
    """The name of one line of this type, in the current language ("Scene", "Sound design")."""
    names = {
        ScriptElementType.SCENE: QCoreApplication.translate("LineTypePresentation", "Scene"),
        ScriptElementType.CHARACTER: QCoreApplication.translate("LineTypePresentation", "Character"),
        ScriptElementType.DIALOG: QCoreApplication.translate("LineTypePresentation", "Dialog"),
        ScriptElementType.INDICATION: QCoreApplication.translate("LineTypePresentation", "Indication"),
        ScriptElementType.SOUND_DESIGN: QCoreApplication.translate("LineTypePresentation", "Sound design"),
        ScriptElementType.MUSIC: QCoreApplication.translate("LineTypePresentation", "Music"),
        ScriptElementType.PLACE: QCoreApplication.translate("LineTypePresentation", "Place and ambience"),
        ScriptElementType.NOTE: QCoreApplication.translate("LineTypePresentation", "Note"),
        ScriptElementType.FRONT_MATTER: QCoreApplication.translate("LineTypePresentation", "Front matter"),
        ScriptElementType.OTHER: QCoreApplication.translate("LineTypePresentation", "Other"),
    }
    return names[element_type]


def get_type_plural_name(element_type: ScriptElementType) -> str:
    """The name of the lines of this type, as a list tab says it ("Scenes", "Notes")."""
    plural_names = {
        ScriptElementType.SCENE: QCoreApplication.translate("LineTypePresentation", "Scenes", "list tab"),
        ScriptElementType.CHARACTER: QCoreApplication.translate("LineTypePresentation", "Characters", "list tab"),
        ScriptElementType.DIALOG: QCoreApplication.translate("LineTypePresentation", "Dialog", "list tab"),
        ScriptElementType.INDICATION: QCoreApplication.translate("LineTypePresentation", "Indications", "list tab"),
        ScriptElementType.SOUND_DESIGN: QCoreApplication.translate("LineTypePresentation", "Sound design", "list tab"),
        ScriptElementType.MUSIC: QCoreApplication.translate("LineTypePresentation", "Music", "list tab"),
        ScriptElementType.PLACE: QCoreApplication.translate("LineTypePresentation", "Places", "list tab"),
        ScriptElementType.NOTE: QCoreApplication.translate("LineTypePresentation", "Notes", "list tab"),
    }
    return plural_names.get(element_type, get_type_name(element_type))


def get_type_style(element_type: ScriptElementType) -> LineTypeStyle:
    """The look of a line type (color, icon)."""
    return _STYLES[element_type]


def get_type_color(element_type: ScriptElementType, is_dark: bool) -> QColor | None:
    """The color of the type in the current theme, light or dark, None to keep the text color."""
    color_token = _STYLES[element_type].color_token
    return get_theme_tokens(is_dark).color(color_token) if color_token else None


def build_type_icon(element_type: ScriptElementType, is_dark: bool) -> QIcon:
    """A small square of the type color (empty for a type drawn in the text color)."""
    type_color = get_type_color(element_type, is_dark)
    if type_color is None:
        return QIcon()
    return build_color_icon(type_color.name(), _COLOR_ICON_SIZE)
