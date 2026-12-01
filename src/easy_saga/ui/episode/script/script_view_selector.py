"""The Script feature's tabs: Script (the full script), then Scenes, Characters, Dialog… (one list each).

The buttons are colored like the text, so the row is also the color legend.
A list button dragged out goes to the project tree; a list node of the tree dropped on the row
becomes a button again.
"""

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.docking.page_buttons import add_docking_action
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.view_button_row import ViewButtonRow
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.common.theme.style_state import set_text_color
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_overview import ScriptOccurrence, list_occurrences
from easy_saga.core.episode.script.line_types import (
    is_cue_type,
    is_dialog_type,
    is_scene_heading_type,
    list_editable_types,
)
from easy_saga.ui.common.navigation_element_drag import (
    LIST_KEY_PREFIX,
    ElementDragStarter,
    ElementDropTarget,
    build_list_key,
)
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.episode.script.line_type_presentation import get_type_color, get_type_plural_name

# View keys: the full script, one per element type, and the doubtful segments.
SCRIPT_VIEW = "script"
TO_CHECK_VIEW = "to_check"
_ELEMENT_TYPE_VIEWS = list_editable_types()  # one list tab per type the user chooses from
VIEW_KEYS = (SCRIPT_VIEW, *(element_type.value for element_type in _ELEMENT_TYPE_VIEWS), TO_CHECK_VIEW)
# The list tabs the Script tab treats apart (the characters have their own view).
SCENES_VIEW = next(element_type.value for element_type in _ELEMENT_TYPE_VIEWS if is_scene_heading_type(element_type))
CHARACTERS_VIEW = next(element_type.value for element_type in _ELEMENT_TYPE_VIEWS if is_cue_type(element_type))
DIALOG_VIEW = next(element_type.value for element_type in _ELEMENT_TYPE_VIEWS if is_dialog_type(element_type))


def list_view_occurrences(analyzed_script: AnalyzedScript | None, view_key: str) -> list[ScriptOccurrence]:
    """Segments shown by a list view ("to_check" = doubtful segments of any type)."""
    if analyzed_script is None:
        return []
    if view_key == TO_CHECK_VIEW:
        return list_occurrences(analyzed_script, only_doubtful=True)
    return list_occurrences(analyzed_script, {ScriptElementType(view_key)})


def count_items_per_view(analyzed_script: AnalyzedScript) -> dict[str, int]:
    """Number of items each view would list, shown on its button."""
    counts_by_view = {
        view_key: len(list_view_occurrences(analyzed_script, view_key))
        for view_key in VIEW_KEYS
        if view_key not in (SCRIPT_VIEW, CHARACTERS_VIEW)
    }
    counts_by_view[CHARACTERS_VIEW] = len(analyzed_script.character_names)
    return counts_by_view


# Called with the right-click menu of a list button and its view key, to add actions (e.g. Move to tree).
ButtonMenuExtender = Callable[[QMenu, str], None]


class ScriptViewSelector(ViewButtonRow):
    """The feature's tabs: exclusive view buttons with counts, colored like the text, dragged to the tree."""

    list_dropped = Signal(str)  # element key of a list node dropped on the row: show it as a button

    def __init__(self) -> None:
        super().__init__(VIEW_KEYS)
        self.setObjectName("ScriptViewSelector")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        # A list node of the tree (e.g. Dialog) dropped on the row becomes a button again.
        self.list_drop = ElementDropTarget(self, LIST_KEY_PREFIX)
        self.list_drop.element_dropped.connect(self.list_dropped)
        self.button_drag = ElementDragStarter(self, self._get_list_key_of)
        self.page_finder: Callable[[str], DockableArea] | None = None  # the page of a view (given by the tab)
        self._counts_by_view: dict[str, int] = {}
        self._button_menu_extender: ButtonMenuExtender | None = None
        for view_key, view_button in self.view_buttons.items():
            view_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view_button.customContextMenuRequested.connect(
                lambda menu_position, key=view_key: self._show_button_menu(key, menu_position)
            )
            if view_key != SCRIPT_VIEW:
                self.button_drag.watch(view_button)  # a list button dragged (not clicked) leaves for the tree
        self._update_colors()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._update_colors)

    def set_counts(self, counts_by_view: dict[str, int]) -> None:
        """Show how many items each view has; views with nothing are disabled."""
        self._counts_by_view = counts_by_view
        for view_key, view_button in self.view_buttons.items():
            view_button.setEnabled(view_key == SCRIPT_VIEW or counts_by_view.get(view_key, 0) > 0)
        self.retranslate()

    def set_button_menu_extender(self, button_menu_extender: ButtonMenuExtender) -> None:
        """Let the owner add actions to the right-click menu of a list button."""
        self._button_menu_extender = button_menu_extender

    def build_button_menu(self, view_key: str) -> QMenu:
        """The right-click menu of a list button (filled by the extender)."""
        button_menu = QMenu(self)
        if self.page_finder is not None:
            add_docking_action(button_menu, self.page_finder(view_key))
        if self._button_menu_extender is not None and view_key != SCRIPT_VIEW:
            self._button_menu_extender(button_menu, view_key)
        return button_menu

    def set_shown_views(self, shown_view_keys: list[str]) -> None:
        """Show only these list buttons (the user may put the other lists in the project tree, or hide them)."""
        for view_key, view_button in self.view_buttons.items():
            view_button.setVisible(view_key == SCRIPT_VIEW or view_key in shown_view_keys)

    def retranslate(self) -> None:
        """Button texts in the current language, with their counts."""
        view_names = {
            SCRIPT_VIEW: self.tr("Script"),
            **{element_type.value: get_type_plural_name(element_type) for element_type in _ELEMENT_TYPE_VIEWS},
            TO_CHECK_VIEW: self.tr("To check"),
        }
        for view_key, view_button in self.view_buttons.items():
            view_count = self._counts_by_view.get(view_key)
            view_button.setText(
                view_names[view_key] if view_count is None else f"{view_names[view_key]} ({view_count})"
            )
            if view_key != SCRIPT_VIEW:
                view_button.setToolTip(self.tr("Drag this tab onto the project tree to show the list there"))

    # ----- Drag and drop between the list buttons and the project tree ----------

    def _get_list_key_of(self, view_button: QWidget, _position: QPoint) -> str | None:
        view_key = next((key for key, button in self.view_buttons.items() if button is view_button), None)
        return build_list_key(view_key) if view_key is not None else None

    def _show_button_menu(self, view_key: str, menu_position: QPoint) -> None:
        button_menu = self.build_button_menu(view_key)
        show_menu(button_menu, self.view_buttons[view_key].mapToGlobal(menu_position))

    def _update_colors(self) -> None:
        """Color each button like its element type in the text (legend role)."""
        is_dark = is_dark_palette(self.palette())
        for element_type in _ELEMENT_TYPE_VIEWS:
            color = get_type_color(element_type, is_dark)
            set_text_color(self.view_buttons[element_type.value], color)
        # The theme's warning color, as the dotted underline of doubtful segments in the text.
        set_text_color(self.view_buttons[TO_CHECK_VIEW], current_tokens().color("warning"))
