"""Lower part of the Script navigator: the episode's characters, to highlight in the script.

A click selects one character; Cmd-click (Ctrl-click on Windows and Linux) adds or removes one,
Shift-click selects a range: the native multi-selection of the list. Each selected character's
name is colored on its cue lines, and its color shows in a small square next to it. A click on
that square chooses the character's own color (saved in the project); the others take the
selection colors of the settings, in the order they were selected. A character with its own color
always shows its square, selected or not. A click on a name also jumps to the character's next line
in the script (right-click ▸ Jump to the next line on click turns it off; an app setting).
"""

from PySide6.QtCore import QEvent, QObject, QPoint, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QAction, QIcon, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.color_choice import ColorMenu
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.character_menu import add_character_actions
from easy_saga.core.episode.script.character_highlight import assign_highlight_colors
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon, load_slot_colors
from easy_saga.ui.common.search_field import SearchField

_SWATCH_SIZE = 12
_SWATCH_MARGIN = 4  # space the list leaves around an item's icon
_CHARACTER_NAME_ROLE = Qt.ItemDataRole.UserRole
_JUMP_ON_CLICK_SETTING = "script/character_click_jumps"


class CharacterHighlightPanel(QWidget):
    """Character list with multi-selection; emits the color of each selected character."""

    highlight_changed = Signal(dict)  # character name -> color, for the selected characters
    character_color_chosen = Signal(str, str)  # character name, own color ("" goes back to the selection colors)
    highlight_settings_requested = Signal()  # right-click ▸ Highlight colors…
    hide_requested = Signal()  # right-click ▸ Hide the navigator
    character_clicked = Signal(str)  # a name clicked (and selected) while "Jump to the next line on click" is on
    character_rename_requested = Signal(str)  # right-click ▸ Rename…
    character_export_requested = Signal(str)  # right-click ▸ Export the lines of…
    character_rename_typed = Signal(str, str)  # right-click ▸ X is the same character as ▸ Y: (X, Y), merged

    def __init__(self) -> None:
        super().__init__()
        self._selection_order: list[str] = []  # selected names, in the order the user selected them
        self._own_colors: dict[str, str] = {}
        self._slot_colors = load_slot_colors()
        self._colors_by_name: dict[str, str] = {}
        self._menu_character_name = ""  # character under the mouse when the menu opened
        self.title_label = QLabel()
        # Hides the names that do not match; the selected characters stay highlighted even when hidden.
        self.character_search_field = SearchField()
        self.character_search_field.textChanged.connect(self._filter_characters)
        self.character_list = QListWidget()
        self.character_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.character_list.setIconSize(QSize(_SWATCH_SIZE, _SWATCH_SIZE))
        self.character_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.character_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.character_list.itemSelectionChanged.connect(self._on_selection_changed)
        self.character_list.itemClicked.connect(self._on_item_clicked)
        self.character_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.character_list.customContextMenuRequested.connect(self._show_context_menu)
        # A click on a color square chooses a color instead of changing the selection.
        self.character_list.viewport().installEventFilter(self)
        self._build_menu_actions()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.title_label)
        layout.addWidget(self.character_search_field)
        layout.addWidget(self.character_list, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- Data ---------------------------------------------------------------

    def set_characters(self, character_names: tuple[str, ...]) -> None:
        """Show these characters; the ones still there stay selected."""
        if character_names == self._list_shown_names():
            return
        self._selection_order = [name for name in self._selection_order if name in character_names]
        self.character_list.blockSignals(True)
        self.character_list.clear()
        for character_name in character_names:
            character_item = QListWidgetItem(character_name)
            character_item.setData(_CHARACTER_NAME_ROLE, character_name)
            character_item.setToolTip(character_name)
            self.character_list.addItem(character_item)
            character_item.setSelected(character_name in self._selection_order)
        self.character_list.blockSignals(False)
        self._filter_characters(self.character_search_field.text())
        self._update_colors()

    def set_own_colors(self, own_colors: dict[str, str]) -> None:
        """The colors the user gave to some characters (saved in the project)."""
        if own_colors != self._own_colors:
            self._own_colors = dict(own_colors)
            self._update_colors()

    def set_slot_colors(self, slot_colors: list[str]) -> None:
        """The selection colors of the settings changed."""
        self._slot_colors = list(slot_colors)
        self._update_colors()

    def get_highlight_colors(self) -> dict[str, str]:
        """Character name -> color, for the selected characters."""
        return dict(self._colors_by_name)

    def choose_character_color(self, character_name: str, color: str) -> None:
        """Give a character its own color ("" for the selection colors), shown at once and saved by the project."""
        if color:
            self._own_colors[character_name] = color
        else:
            self._own_colors.pop(character_name, None)
        self._update_colors()
        self.character_color_chosen.emit(character_name, color)

    def rename_character(self, old_name: str, new_name: str) -> None:
        """A character was renamed: it stays selected with the same color (the new list comes after)."""
        self._selection_order = [new_name if name == old_name else name for name in self._selection_order]
        self._colors_by_name = {
            new_name if name == old_name else name: color for name, color in self._colors_by_name.items()
        }

    def get_current_character_name(self) -> str:
        """The character of the current item ("" without one)."""
        current_item = self.character_list.currentItem()
        return current_item.data(_CHARACTER_NAME_ROLE) if current_item is not None else ""

    def clear_highlight(self) -> None:
        self.character_list.clearSelection()

    # ----- Events -------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.character_list.viewport() and event.type() == QEvent.Type.MouseButtonPress:
            mouse_event: QMouseEvent = event
            clicked_item = self._find_item_with_swatch_at(mouse_event.position().toPoint())
            if clicked_item is not None and mouse_event.button() == Qt.MouseButton.LeftButton:
                self._show_color_menu(clicked_item.data(_CHARACTER_NAME_ROLE), mouse_event.globalPosition().toPoint())
                return True
        return super().eventFilter(watched, event)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.title_label.setText(self.tr("Characters"))
        self.character_search_field.setPlaceholderText(self.tr("Search a character"))
        self.character_list.setToolTip(
            self.tr(
                "Click to highlight a character in the script; "
                "Cmd-click or Ctrl-click to add one, Shift-click for a range. "
                "Click the color square to choose the character's own color."
            )
        )
        self.highlight_settings_action.setText(self.tr("Highlight colors…"))
        self.reset_color_action.setText(self.tr("Use the selection color"))
        self.clear_highlight_action.setText(self.tr("Clear the highlight"))
        self.show_scenes_action.setText(self.tr("Show scenes"))
        self.hide_action.setText(self.tr("Hide the navigator"))
        self.jump_on_click_action.setText(self.tr("Jump to the next line on click"))

    # ----- Private ------------------------------------------------------------

    def _build_menu_actions(self) -> None:
        self.color_menu = ColorMenu(self)  # opened by a click on a color square
        self._color_menu_character_name = ""
        self.color_menu.color_chosen.connect(
            lambda chosen_color: self.choose_character_color(self._color_menu_character_name, chosen_color)
        )
        self.highlight_settings_action = QAction(self)
        self.highlight_settings_action.triggered.connect(self.highlight_settings_requested)
        self.reset_color_action = QAction(self)
        self.reset_color_action.triggered.connect(lambda: self.choose_character_color(self._menu_character_name, ""))
        self.clear_highlight_action = QAction(self)
        self.clear_highlight_action.triggered.connect(self.clear_highlight)
        self.show_scenes_action = QAction(self, checkable=True)  # the navigator shows or hides the scenes
        self.hide_action = QAction(self)
        self.hide_action.triggered.connect(self.hide_requested)
        self.jump_on_click_action = QAction(self, checkable=True)
        self.jump_on_click_action.setChecked(QSettings().value(_JUMP_ON_CLICK_SETTING, True, type=bool))
        self.jump_on_click_action.toggled.connect(lambda is_on: QSettings().setValue(_JUMP_ON_CLICK_SETTING, is_on))

    def _show_context_menu(self, menu_position: QPoint) -> None:
        item_under_mouse = self.character_list.itemAt(menu_position)
        character_name = item_under_mouse.data(_CHARACTER_NAME_ROLE) if item_under_mouse else ""
        context_menu = self.build_context_menu(character_name)
        context_menu.exec(self.character_list.viewport().mapToGlobal(menu_position))
        context_menu.deleteLater()

    def build_context_menu(self, character_name: str) -> QMenu:
        """The right-click menu on a character ("": on no character): its actions, then the highlight's."""
        self._menu_character_name = character_name
        self.reset_color_action.setEnabled(self._menu_character_name in self._own_colors)
        self.clear_highlight_action.setEnabled(bool(self._selection_order))
        context_menu = QMenu(self)
        if self._menu_character_name:  # the same character actions as every other menu
            add_character_actions(
                context_menu,
                self._menu_character_name,
                self._list_shown_names(),
                self.character_rename_requested.emit,
                self.character_rename_typed.emit,
                self.character_export_requested.emit,
            )
            context_menu.addSeparator()
        context_menu.addAction(self.highlight_settings_action)
        context_menu.addAction(self.reset_color_action)
        context_menu.addAction(self.clear_highlight_action)
        context_menu.addAction(self.jump_on_click_action)
        context_menu.addSeparator()
        context_menu.addAction(self.show_scenes_action)
        context_menu.addAction(self.hide_action)
        return context_menu

    def _on_item_clicked(self, clicked_item: QListWidgetItem) -> None:
        """Jump to the character's next line: not when the click unselected it, nor for a Shift-click range."""
        is_range_click = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.jump_on_click_action.isChecked() and clicked_item.isSelected() and not is_range_click:
            self.character_clicked.emit(clicked_item.data(_CHARACTER_NAME_ROLE))

    def _on_selection_changed(self) -> None:
        """Keep the selection order: names still selected keep their place, new ones go last (in list order)."""
        selected_names = [item.data(_CHARACTER_NAME_ROLE) for item in self._list_items() if item.isSelected()]
        kept_names = [name for name in self._selection_order if name in selected_names]
        new_names = [name for name in selected_names if name not in kept_names]
        self._selection_order = kept_names + new_names
        self._update_colors()

    def _update_colors(self) -> None:
        """Assign the colors, show them in the squares and tell the script."""
        self._colors_by_name = assign_highlight_colors(
            self._selection_order, self._own_colors, self._slot_colors, self._colors_by_name
        )
        empty_icon = _build_empty_icon()
        for character_item in self._list_items():
            color = self._get_shown_color(character_item.data(_CHARACTER_NAME_ROLE))
            character_item.setIcon(build_color_swatch_icon(color, _SWATCH_SIZE) if color else empty_icon)
        self.highlight_changed.emit(dict(self._colors_by_name))

    def get_slot_colors(self) -> list[str]:
        """The selection colors, in order."""
        return list(self._slot_colors)

    def get_own_colors(self) -> dict[str, str]:
        """The colors the user gave to characters (name -> color)."""
        return dict(self._own_colors)

    def _get_shown_color(self, character_name: str) -> str:
        """The color of the square: the highlight color when selected, else the own color, else "" (no square)."""
        return self._colors_by_name.get(character_name) or self._own_colors.get(character_name, "")

    def _show_color_menu(self, character_name: str, global_position: QPoint) -> None:
        """A click on the color square: the palette, at the click (the system dialog behind "Other color…")."""
        self._color_menu_character_name = character_name
        self.color_menu.current_color = self._get_shown_color(character_name)
        self.color_menu.dialog_title = self.tr("Color of {0}").format(character_name)
        self.color_menu.popup(global_position)

    def _find_item_with_swatch_at(self, viewport_position: QPoint) -> QListWidgetItem | None:
        """The item whose color square (selected, or with an own color) is under this point, else None."""
        clicked_item = self.character_list.itemAt(viewport_position)
        if clicked_item is None or not self._get_shown_color(clicked_item.data(_CHARACTER_NAME_ROLE)):
            return None
        item_rect = self.character_list.visualItemRect(clicked_item)
        # The icon is drawn at the left of the item, after a small margin.
        swatch_right = item_rect.left() + self.character_list.iconSize().width() + 2 * _SWATCH_MARGIN
        return clicked_item if viewport_position.x() <= swatch_right else None

    def _filter_characters(self, search_text: str) -> None:
        """Show only the names containing the search (ignoring case)."""
        folded_search = search_text.casefold()
        for character_item in self._list_items():
            character_item.setHidden(folded_search not in character_item.text().casefold())

    def _list_items(self) -> list[QListWidgetItem]:
        return [self.character_list.item(row) for row in range(self.character_list.count())]

    def _list_shown_names(self) -> tuple[str, ...]:
        return tuple(item.data(_CHARACTER_NAME_ROLE) for item in self._list_items())


def _build_empty_icon() -> QIcon:
    """A transparent icon: names stay aligned whether a square is shown or not."""
    empty_pixmap = QPixmap(_SWATCH_SIZE, _SWATCH_SIZE)
    empty_pixmap.fill(Qt.GlobalColor.transparent)
    return QIcon(empty_pixmap)
