"""The list of an episode's characters with their recording setups, and its search: one look in every feature.

A search field over a tree (`character_setup_tree_model.py`: Character, Lines, Words, First scene; a character with
setups has a row per setup under it, always shown), the most talkative first. Script ▸ Characters gives its own model
(renaming, drags) and wires the search itself (it keeps the episode's chosen character while filtering); Edit and Mix ▸
Characters uses it as it is and follows `chosen_changed`.
"""

from collections.abc import Callable

from PySide6.QtCore import QItemSelection, QModelIndex, Qt, Signal
from PySide6.QtWidgets import QMenu, QTreeView, QVBoxLayout, QWidget

from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.character_setup_tree_model import (
    COLUMN_COUNT,
    LINES_COLUMN,
    NAME_COLUMN,
    CharacterSetupTreeModel,
    build_setup_rows_by_name,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField, SearchProxyModel
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior


class CharacterSetupList(QWidget):
    """The search field and the tree of the characters and their setups."""

    chosen_changed = Signal(str, object)  # (character name, setup id or None for the character's row), or ("", None)

    def __init__(
        self,
        tree_model: CharacterSetupTreeModel | None = None,
        is_search_wired: bool = True,
        add_row_actions: Callable[[QMenu, tuple[str, str | None]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """`is_search_wired` False: the owner filters (`set_search_text`) when the field changes. `add_row_actions`:
        the owner's actions in a row's right-click menu, given the row as (character name, setup id or None); without
        it the owner may keep its own menu."""
        super().__init__(parent)
        self.tree_model = tree_model or CharacterSetupTreeModel()
        self.proxy_model = SearchProxyModel(self, NAME_COLUMN, is_recursive=True)
        self.proxy_model.setSourceModel(self.tree_model)
        self.proxy_model.setAutoAcceptChildRows(True)  # the search keeps a character with all its setup rows
        self.search_field = SearchField()
        self.tree = QTreeView()
        self.tree.setModel(self.proxy_model)
        self.behavior = attach_table_behavior(self.tree, self._get_row_at, add_row_actions=add_row_actions)
        self.tree.setExpandsOnDoubleClick(False)  # the setups are always shown
        self.tree.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self._is_filtering = False
        if is_search_wired:
            self.search_field.textChanged.connect(self.set_search_text)
        list_layout = QVBoxLayout(self)  # the search above its list, as `layout_helpers.stack_vertically` does
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.addWidget(self.search_field)
        list_layout.addWidget(self.tree, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_characters(self, character_stats: list[CharacterStats], recording_setups: EpisodeRecordingSetups) -> None:
        """The characters with their setup rows, the most talkative first; the chosen row stays chosen."""
        chosen_name, chosen_setup_id = self.get_chosen()
        self._is_filtering = True
        self.tree_model.set_character_stats(
            character_stats, build_setup_rows_by_name(character_stats, recording_setups)
        )
        self.tree.sortByColumn(LINES_COLUMN, Qt.SortOrder.DescendingOrder)
        self.tree.expandAll()
        self._is_filtering = False
        if chosen_name:
            self.choose(chosen_name, chosen_setup_id)

    def get_chosen(self) -> tuple[str, str | None]:
        """The chosen character and setup id (None: the character's own row); ("", None) without one."""
        current_index = self.tree.currentIndex()
        if not current_index.isValid() or not self.tree.selectionModel().hasSelection():
            return "", None
        source_index = self.proxy_model.mapToSource(current_index.siblingAtColumn(0))
        return self.tree_model.get_character_name_at(source_index), self.tree_model.get_setup_id_at(source_index)

    def choose(self, character_name: str, setup_id: str | None = None) -> bool:
        """Choose a character's row (or one of its setup rows); False when the list does not show it. The rows are
        sorted by lines: the setups too (the most used first)."""
        for row in range(self.proxy_model.rowCount()):
            character_index = self.proxy_model.index(row, 0)
            if self._get_character_name_at(character_index) != character_name:
                continue
            chosen_index = character_index
            for setup_row in range(self.proxy_model.rowCount(character_index)):
                setup_index = self.proxy_model.index(setup_row, 0, character_index)
                if setup_id is not None and self._get_setup_id_at(setup_index) == setup_id:
                    chosen_index = setup_index
            self.tree.setCurrentIndex(chosen_index)
            return True
        return False

    def set_search_text(self, search_text: str) -> None:
        """Show the characters whose name holds the text (with all their setups); the chosen row stays chosen."""
        chosen_name, chosen_setup_id = self.get_chosen()
        self._is_filtering = True
        self.proxy_model.set_search_text(search_text)
        is_still_shown = not chosen_name or self.choose(chosen_name, chosen_setup_id)
        if not is_still_shown:
            self.tree.selectionModel().clear()
        self._is_filtering = False
        if not is_still_shown:
            self.chosen_changed.emit("", None)

    def retranslate(self) -> None:
        self.search_field.setPlaceholderText(self.tr("Search a character"))
        self.tree.setAccessibleName(self.tr("Characters and setups"))
        self.tree_model.normal_voice_title = self.tr("(normal voice)")
        self.tree_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, COLUMN_COUNT - 1)

    def _on_selection_changed(self, _selected: QItemSelection, _deselected: QItemSelection) -> None:
        if not self._is_filtering:
            self.chosen_changed.emit(*self.get_chosen())

    def _get_row_at(self, proxy_index: QModelIndex) -> tuple[str, str | None] | None:
        """(character name, setup id or None) of a row, for the right-click menu."""
        if not proxy_index.isValid():
            return None
        source_index = self.proxy_model.mapToSource(proxy_index.siblingAtColumn(0))
        return self.tree_model.get_character_name_at(source_index), self.tree_model.get_setup_id_at(source_index)

    def _get_character_name_at(self, proxy_index: QModelIndex) -> str:
        return self.tree_model.get_character_name_at(self.proxy_model.mapToSource(proxy_index))

    def _get_setup_id_at(self, proxy_index: QModelIndex) -> str | None:
        return self.tree_model.get_setup_id_at(self.proxy_model.mapToSource(proxy_index))
