"""The Script feature's tabs: Script (the full script), then Scenes, Characters, Dialog… (one list each).

The buttons are colored like the text, so the row is also the color legend.
A list button dragged out goes to the project tree; a list node of the tree dropped on the row
becomes a button again.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QButtonGroup, QMenu, QToolButton, QWidget

from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.common.theme.style_state import set_style_state, set_text_color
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
    build_list_key,
    is_drag_distance,
    read_dragged_element,
    start_element_drag,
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


class ScriptViewSelector(QWidget):
    """The feature's tabs: exclusive view buttons with counts."""

    view_selected = Signal(str)  # one of VIEW_KEYS
    list_dropped = Signal(str)  # element key of a list node dropped on the row: show it as a button

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("ScriptViewSelector")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        self.setAcceptDrops(True)
        self._press_position: QPoint | None = None
        self._counts_by_view: dict[str, int] = {}
        self._button_menu_extender: ButtonMenuExtender | None = None
        self._view_button_group = QButtonGroup(self)
        self.view_buttons = {view_key: QToolButton(checkable=True) for view_key in VIEW_KEYS}
        layout = FlowLayout(self, spacing.SPACING_XS, spacing.SPACING_XS)  # wraps when narrow: no minimum width
        layout.setContentsMargins(spacing.SPACING_S, spacing.SPACING_S, spacing.SPACING_S, spacing.SPACING_XS)
        for view_key, view_button in self.view_buttons.items():
            self._view_button_group.addButton(view_button)
            view_button.clicked.connect(lambda _checked, key=view_key: self.view_selected.emit(key))
            if view_key != SCRIPT_VIEW:
                view_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                view_button.customContextMenuRequested.connect(
                    lambda menu_position, key=view_key: self._show_button_menu(key, menu_position)
                )
                view_button.installEventFilter(self)  # dragging the button out to the tree
            layout.addWidget(view_button)
        self.view_buttons[SCRIPT_VIEW].setChecked(True)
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
        if self._button_menu_extender is not None:
            self._button_menu_extender(button_menu, view_key)
        return button_menu

    def set_shown_views(self, shown_view_keys: list[str]) -> None:
        """Show only these list buttons (the user may put the other lists in the project tree, or hide them)."""
        for view_key, view_button in self.view_buttons.items():
            view_button.setVisible(view_key == SCRIPT_VIEW or view_key in shown_view_keys)

    def select_view(self, view_key: str) -> None:
        """Check the button of a view (without emitting view_selected)."""
        self.view_buttons[view_key].setChecked(True)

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

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """A list button dragged (not clicked) leaves for the tree: the drag carries its list."""
        if watched in self.view_buttons.values() and isinstance(event, QMouseEvent):
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._press_position = event.position().toPoint()
            elif event.type() == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                if is_drag_distance(self._press_position, event.position().toPoint()):
                    self._start_button_drag(watched)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._press_position = None
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Only a list node of the tree (e.g. Dialog) can be dropped here, to become a button again."""
        if not _get_dragged_list_key(event):
            event.ignore()
            return
        set_style_state(self, "dropTarget", True)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QEvent) -> None:
        set_style_state(self, "dropTarget", False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        set_style_state(self, "dropTarget", False)
        list_key = _get_dragged_list_key(event)
        if list_key:
            event.acceptProposedAction()
            self.list_dropped.emit(list_key)

    def _start_button_drag(self, view_button: QToolButton) -> None:
        self._press_position = None
        view_button.setDown(False)  # a drag is not a click
        view_key = next(key for key, button in self.view_buttons.items() if button is view_button)
        start_element_drag(view_button, build_list_key(view_key))

    def _show_button_menu(self, view_key: str, menu_position: QPoint) -> None:
        button_menu = self.build_button_menu(view_key)
        if not button_menu.isEmpty():
            button_menu.exec(self.view_buttons[view_key].mapToGlobal(menu_position))
        button_menu.deleteLater()

    def _update_colors(self) -> None:
        """Color each button like its element type in the text (legend role)."""
        is_dark = is_dark_palette(self.palette())
        for element_type in _ELEMENT_TYPE_VIEWS:
            color = get_type_color(element_type, is_dark)
            set_text_color(self.view_buttons[element_type.value], color)
        # The theme's warning color, as the dotted underline of doubtful segments in the text.
        set_text_color(self.view_buttons[TO_CHECK_VIEW], current_tokens().color("warning"))


def _get_dragged_list_key(event: QDragEnterEvent | QDropEvent) -> str | None:
    element_key = read_dragged_element(event.mimeData())
    return element_key if element_key and element_key.startswith(LIST_KEY_PREFIX) else None
