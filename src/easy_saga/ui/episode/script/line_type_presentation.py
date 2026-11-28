"""How each line type looks in the app: its translated name (singular and plural), its colors, its icon.

The one place for the presentation of a line type (what a type *does* is in `core/episode/script/line_types.py`).
The colors are those of the original text view, the list tabs, the margin tags and the type menus.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QColor, QIcon, QPixmap

from easy_saga.core.episode.script.script_element_type import ScriptElementType

_COLOR_ICON_SIZE = 12


@dataclass(frozen=True)
class LineTypeStyle:
    """Colors on a light and on a dark background ("" keeps the text color), and the style of the original text."""

    light_color: str = ""
    dark_color: str = ""
    is_bold: bool = False
    is_italic: bool = False


_STYLES = {
    ScriptElementType.SCENE: LineTypeStyle("#0b7a3b", "#7ee2a8", is_bold=True),
    ScriptElementType.CHARACTER: LineTypeStyle("#1f5fbf", "#7fb2ff", is_bold=True),
    ScriptElementType.DIALOG: LineTypeStyle(),  # the text color
    ScriptElementType.INDICATION: LineTypeStyle("#6b6b6b", "#a8a8a8", is_italic=True),
    ScriptElementType.SOUND_DESIGN: LineTypeStyle("#c25e00", "#ffa657"),
    ScriptElementType.MUSIC: LineTypeStyle("#8a3ab9", "#d2a8ff"),
    ScriptElementType.PLACE: LineTypeStyle("#0e7c86", "#6fd6dd"),
    ScriptElementType.NOTE: LineTypeStyle("#9a9a9a", "#7a7a7a", is_italic=True),
    ScriptElementType.FRONT_MATTER: LineTypeStyle("#9a9a9a", "#7a7a7a"),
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
    return _STYLES[element_type]


def get_type_color(element_type: ScriptElementType, is_dark: bool) -> QColor | None:
    """The color of the type in the current mode, None to keep the text color."""
    style = _STYLES[element_type]
    color_name = style.dark_color if is_dark else style.light_color
    return QColor(color_name) if color_name else None


def build_type_icon(element_type: ScriptElementType, is_dark: bool) -> QIcon:
    """A small square of the type color (empty for a type drawn in the text color)."""
    type_color = get_type_color(element_type, is_dark)
    if type_color is None:
        return QIcon()
    color_square = QPixmap(_COLOR_ICON_SIZE, _COLOR_ICON_SIZE)
    color_square.fill(type_color)
    return QIcon(color_square)
