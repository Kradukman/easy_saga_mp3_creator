"""The "Change type ▸" menu shared by the script view and the script editor.

One action per element type, with a square of the type color, the current type checked.
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QColor, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.core.script_analysis.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.script_highlighter import get_element_type_color, is_dark_palette

# Types offered in the menu, in the order of the view buttons.
CORRECTABLE_ELEMENT_TYPES = (
    ScriptElementType.CHAPTER,
    ScriptElementType.CHARACTER,
    ScriptElementType.DIALOG,
    ScriptElementType.INDICATION,
    ScriptElementType.SOUND_DESIGN,
    ScriptElementType.MUSIC,
    ScriptElementType.NOTE,
)
_COLOR_ICON_SIZE = 12


def build_change_type_menu(
    parent: QWidget,
    palette: QPalette,
    current_type: ScriptElementType | None,
    on_type_chosen: Callable[[ScriptElementType], None],
) -> QMenu:
    """The submenu; `on_type_chosen(element_type)` is called when the user picks a type."""
    change_type_menu = QMenu(QCoreApplication.translate("ChangeTypeMenu", "Change type"), parent)
    is_dark = is_dark_palette(palette)
    type_names = get_translated_type_names()
    for element_type in CORRECTABLE_ELEMENT_TYPES:
        type_action = change_type_menu.addAction(
            build_color_icon(get_element_type_color(element_type, is_dark)), type_names[element_type]
        )
        type_action.setCheckable(True)
        type_action.setChecked(element_type == current_type)
        type_action.triggered.connect(lambda _checked, chosen_type=element_type: on_type_chosen(chosen_type))
    return change_type_menu


def get_translated_type_names() -> dict[ScriptElementType, str]:
    """Names of the element types in the current language."""
    return {
        ScriptElementType.CHAPTER: QCoreApplication.translate("ChangeTypeMenu", "Chapter"),
        ScriptElementType.CHARACTER: QCoreApplication.translate("ChangeTypeMenu", "Character"),
        ScriptElementType.DIALOG: QCoreApplication.translate("ChangeTypeMenu", "Dialog"),
        ScriptElementType.INDICATION: QCoreApplication.translate("ChangeTypeMenu", "Indication"),
        ScriptElementType.SOUND_DESIGN: QCoreApplication.translate("ChangeTypeMenu", "Sound design"),
        ScriptElementType.MUSIC: QCoreApplication.translate("ChangeTypeMenu", "Music"),
        ScriptElementType.NOTE: QCoreApplication.translate("ChangeTypeMenu", "Note"),
    }


def build_color_icon(color: QColor | None) -> QIcon:
    """Small square of the type color (empty for types drawn in the normal text color)."""
    if color is None:
        return QIcon()
    color_square = QPixmap(_COLOR_ICON_SIZE, _COLOR_ICON_SIZE)
    color_square.fill(color)
    return QIcon(color_square)
