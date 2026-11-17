"""The "Change type ▸" menu shared by the script view and the script editor.

One action per type the user can choose (from the line type catalog), with a square of the type
color, the current type checked.
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.core.episode.script.line_types import list_editable_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.episode.script.line_type_presentation import build_type_icon, get_type_name


def build_change_type_menu(
    parent: QWidget,
    palette: QPalette,
    current_type: ScriptElementType | None,
    on_type_chosen: Callable[[ScriptElementType], None],
) -> QMenu:
    """The submenu; `on_type_chosen(element_type)` is called when the user picks a type."""
    change_type_menu = QMenu(QCoreApplication.translate("ChangeTypeMenu", "Change type"), parent)
    is_dark = is_dark_palette(palette)
    for element_type in list_editable_types():
        type_action = change_type_menu.addAction(build_type_icon(element_type, is_dark), get_type_name(element_type))
        type_action.setCheckable(True)
        type_action.setChecked(element_type == current_type)
        type_action.triggered.connect(lambda _checked, chosen_type=element_type: on_type_chosen(chosen_type))
    return change_type_menu
