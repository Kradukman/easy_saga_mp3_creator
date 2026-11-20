"""Characters tab: the saga's characters across all episodes, with their recording setups.

The tree lists each character, and under it its recording setups ("(normal voice)", "VO"…)
with their line counts. Name and description are edited in place; the Episodes column says
where each character speaks (double-click it to open that episode on the character). Drag a
character onto another one (or use the right-click menu) when they are the same.
Selecting a character shows, on the right, the setups to review and all their lines.
Below the tree, "Similar names" proposes the characters that may be one written
differently across episodes (arrows + Return, or a click, to answer).
"""

from PySide6.QtCore import QAbstractItemModel, QItemSelection, QModelIndex, QPoint, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSplitter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.project.project_characters import CharacterAppearance
from easy_saga.core.project.project_model import Actor, ProjectCharacter
from easy_saga.core.project.recording_setups import CharacterLine, SetupSuggestion
from easy_saga.core.episode.script.character_suggestions import SimilarNamePair
from easy_saga.ui.project.characters.character_detail_panel import CharacterDetailPanel
from easy_saga.ui.project.characters.project_characters_model import (
    ACTOR_COLUMN,
    DESCRIPTION_COLUMN,
    EDITABLE_COLUMNS,
    EPISODES_COLUMN,
    LINES_COLUMN,
    NAME_COLUMN,
    ProjectCharactersModel,
)
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.similar_names_panel import SimilarNamesPanel

_DEFAULT_SPLITTER_SIZES = [650, 450]


class ProjectCharactersTab(QWidget):
    """The global characters tree with a search field, and the detail of the selected character."""

    character_changed = Signal(str, str, str)  # character id, name, description
    characters_merge_requested = Signal(str, str)  # kept character id, merged character id
    episode_character_requested = Signal(str, str)  # episode id, character name in that script
    similar_characters_merge_requested = Signal(str, str)  # merged character name, kept character name
    similar_characters_dismissed = Signal(str, str)  # the two characters are different
    character_selected = Signal(str)  # character id: its details are wanted
    setup_created = Signal(str, str, str)  # character id, marker, setup name
    marker_added_to_setup = Signal(str, str, str)  # character id, marker, setup id
    marker_staged = Signal(str, str)  # character id, marker (not a setup)
    setup_renamed = Signal(str, str, str)  # character id, setup id, new name
    setup_removed = Signal(str, str)  # character id, setup id
    episode_line_requested = Signal(str, int)  # episode id, line index
    actor_assigned = Signal(str, str)  # character id, actor id ("" uncasts)
    character_rename_requested = Signal(str)  # character name: right-click ▸ Rename…

    def __init__(self) -> None:
        super().__init__()
        self._selected_character_id = ""
        self.characters_model = ProjectCharactersModel()
        self.characters_model.character_edited.connect(self.character_changed)
        self.characters_model.setup_renamed.connect(self.setup_renamed)
        self.characters_model.actor_assigned.connect(self.actor_assigned)
        self.characters_model.merge_dropped.connect(self._confirm_merge)
        self.filter_model = QSortFilterProxyModel(self)
        self.filter_model.setSourceModel(self.characters_model)
        self.filter_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.filter_model.setFilterKeyColumn(-1)  # search in every column
        self.filter_model.setRecursiveFilteringEnabled(True)  # a matching setup keeps its character
        self.search_field = QLineEdit()
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self.filter_model.setFilterFixedString)
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.characters_tree = self._build_characters_tree()
        self.detail_panel = self._build_detail_panel()
        self.similar_names_panel = SimilarNamesPanel()
        self.similar_names_panel.merge_requested.connect(self.similar_characters_merge_requested)
        self.similar_names_panel.pair_dismissed.connect(self.similar_characters_dismissed)
        self.similar_names_section = CollapsibleSection(self.similar_names_panel)
        characters_column = QWidget()
        characters_layout = QVBoxLayout(characters_column)
        characters_layout.setContentsMargins(0, 0, spacing.SPACING_M, 0)
        characters_layout.setSpacing(spacing.SPACING_S)
        characters_layout.addWidget(self.search_field)
        characters_layout.addWidget(self.characters_tree, stretch=1)
        characters_layout.addWidget(self.hint_label)
        characters_layout.addWidget(self.similar_names_section)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(characters_column)
        splitter.addWidget(self.detail_panel)
        splitter.setSizes(_DEFAULT_SPLITTER_SIZES)
        style_state.set_text_role(self.hint_label, "muted")
        tab_layout = QVBoxLayout(self)
        spacing.apply_page_margins(tab_layout)
        tab_layout.addWidget(splitter)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_characters(
        self,
        characters: tuple[ProjectCharacter, ...],
        appearances_by_id: dict[str, list[CharacterAppearance]],
        setup_line_counts_by_id: dict[str, dict[str, int]],
        actors: tuple[Actor, ...] = (),
    ) -> None:
        """Show these characters, their setups and actors (the selected character stays selected)."""
        if self.characters_tree.state() == QAbstractItemView.State.EditingState:
            return  # refreshed after the edit, not in the middle of it
        self.characters_model.set_characters(characters, appearances_by_id, setup_line_counts_by_id, actors)
        self.characters_tree.expandAll()  # the only children are the setups: always shown
        self._reselect_character(self._selected_character_id)

    def show_character_details(
        self,
        character: ProjectCharacter | None,
        character_lines: list[CharacterLine],
        suggestions: list[SetupSuggestion],
    ) -> None:
        """The selected character's setups to review and lines (given by the project)."""
        self.detail_panel.show_character(character, character_lines, suggestions)

    def get_selected_character_id(self) -> str:
        """The character whose details are shown ("" when none)."""
        return self._selected_character_id

    def set_similar_characters(self, similar_pairs: list[SimilarNamePair]) -> None:
        """Characters that may be the same one written differently, across all episodes."""
        self.similar_names_panel.set_similar_pairs(similar_pairs)
        self._update_similar_names_title()

    def retranslate(self) -> None:
        self.characters_model.header_titles = [
            self.tr("Name"),
            self.tr("Description"),
            self.tr("Episodes"),
            self.tr("Lines"),
            self.tr("Actor"),
        ]
        self.actor_delegate.no_actor_text = self.tr("(no actor)")
        self.characters_model.normal_voice_title = self.tr("(normal voice)")
        self.characters_model.headerDataChanged.emit(
            Qt.Orientation.Horizontal, 0, len(self.characters_model.header_titles) - 1
        )
        self.search_field.setPlaceholderText(self.tr("Search a character, a description or an episode…"))
        self._update_similar_names_title()
        self.hint_label.setText(
            self.tr(
                "Double-click a name or a description to edit it, the episodes to open one. "
                "Drag a character onto another one when they are the same character. "
                "Recording setups (VO, phone…) are listed under their character."
            )
        )

    def _update_similar_names_title(self) -> None:
        self.similar_names_section.set_title(
            self.tr("Similar names across episodes ({0})").format(self.similar_names_panel.pair_count())
        )

    def _build_characters_tree(self) -> QTreeView:
        characters_tree = QTreeView()
        characters_tree.setModel(self.filter_model)
        characters_tree.setSortingEnabled(True)
        characters_tree.sortByColumn(LINES_COLUMN, Qt.SortOrder.DescendingOrder)
        characters_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        characters_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        characters_tree.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        characters_tree.setDragDropOverwriteMode(True)  # drop onto a row, not between rows
        characters_tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        characters_tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        characters_tree.setAlternatingRowColors(True)
        header = characters_tree.header()
        header.setSectionResizeMode(DESCRIPTION_COLUMN, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(EPISODES_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(NAME_COLUMN, QHeaderView.ResizeMode.ResizeToContents)  # setup names stay readable
        self.actor_delegate = ActorComboDelegate(self.characters_model, characters_tree)
        characters_tree.setItemDelegateForColumn(ACTOR_COLUMN, self.actor_delegate)
        characters_tree.doubleClicked.connect(self._on_cell_double_clicked)
        characters_tree.selectionModel().selectionChanged.connect(self._on_selection_changed)
        characters_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        characters_tree.customContextMenuRequested.connect(self._show_character_menu)
        return characters_tree

    def _build_detail_panel(self) -> CharacterDetailPanel:
        """The right side: the selected character's setups to review and lines."""
        detail_panel = CharacterDetailPanel()
        detail_panel.line_activated.connect(self.episode_line_requested)
        setup_panel = detail_panel.setup_panel
        setup_panel.setup_created.connect(self.setup_created)
        setup_panel.marker_added_to_setup.connect(self.marker_added_to_setup)
        setup_panel.marker_staged.connect(self.marker_staged)
        return detail_panel

    def _on_selection_changed(self, _selected: QItemSelection, _deselected: QItemSelection) -> None:
        """A character (or one of its setups) selected: ask for its details, filter its lines by setup."""
        selected_rows = self.characters_tree.selectionModel().selectedRows()
        if not selected_rows:
            return
        source_index = self.filter_model.mapToSource(selected_rows[0])
        character_id = self.characters_model.get_character_at(source_index).character_id
        if character_id != self._selected_character_id:
            self._selected_character_id = character_id
            self.character_selected.emit(character_id)
        self.detail_panel.set_setup_filter(self.characters_model.get_setup_id_at(source_index))

    def _reselect_character(self, character_id: str) -> None:
        """Select the character again after a refresh of the tree (without asking for its details again)."""
        character_row = self.characters_model.find_character_row(character_id) if character_id else None
        if character_row is None:
            return
        proxy_index = self.filter_model.mapFromSource(self.characters_model.index(character_row, 0))
        self.characters_tree.selectionModel().blockSignals(True)
        self.characters_tree.setCurrentIndex(proxy_index)
        self.characters_tree.selectionModel().blockSignals(False)

    def _on_cell_double_clicked(self, proxy_index: QModelIndex) -> None:
        """Episodes or Lines column: open the episode (a menu when the character is in several)."""
        source_index = self.filter_model.mapToSource(proxy_index)
        is_edited_column = proxy_index.column() in (*EDITABLE_COLUMNS, ACTOR_COLUMN)
        if is_edited_column or self.characters_model.get_setup_id_at(source_index) is not None:
            return
        appearances = self.characters_model.get_appearances(source_index.row())
        if len(appearances) == 1:
            self.episode_character_requested.emit(appearances[0].episode_id, appearances[0].script_name)
        elif appearances:
            episodes_menu = self._build_episodes_menu(appearances)
            episodes_menu.exec(
                self.characters_tree.viewport().mapToGlobal(self.characters_tree.visualRect(proxy_index).center())
            )

    def _show_character_menu(self, menu_position: QPoint) -> None:
        """Open one of the character's episodes, merge the character into another one, or remove a setup."""
        proxy_index = self.characters_tree.indexAt(menu_position)
        if not proxy_index.isValid():
            return
        source_index = self.filter_model.mapToSource(proxy_index)
        character = self.characters_model.get_character_at(source_index)
        setup_id = self.characters_model.get_setup_id_at(source_index)
        if setup_id:
            self._show_setup_menu(menu_position, character, setup_id)
            return
        character_menu = self._build_episodes_menu(self.characters_model.get_appearances(source_index.row()))
        rename_action = QAction(self.tr("Rename…"), character_menu)
        rename_action.triggered.connect(lambda: self.character_rename_requested.emit(character.name))
        first_action = character_menu.actions()[0] if character_menu.actions() else None
        character_menu.insertAction(first_action, rename_action)
        character_menu.insertSeparator(first_action)
        merge_menu = character_menu.addMenu(self.tr("Same character as"))
        for other_row in range(self.characters_model.rowCount()):
            other_character = self.characters_model.get_character(other_row)
            if other_character.character_id != character.character_id:
                merge_action = merge_menu.addAction(other_character.name)
                merge_action.triggered.connect(
                    lambda _checked, kept_id=other_character.character_id: self._confirm_merge(
                        kept_id, character.character_id
                    )
                )
        character_menu.exec(self.characters_tree.viewport().mapToGlobal(menu_position))
        character_menu.deleteLater()

    def _show_setup_menu(self, menu_position: QPoint, character: ProjectCharacter, setup_id: str) -> None:
        setup_menu = QMenu(self)
        remove_action = setup_menu.addAction(self.tr("Remove this setup (its lines go back to the normal voice)"))
        remove_action.triggered.connect(lambda: self.setup_removed.emit(character.character_id, setup_id))
        setup_menu.exec(self.characters_tree.viewport().mapToGlobal(menu_position))
        setup_menu.deleteLater()

    def _build_episodes_menu(self, appearances: list[CharacterAppearance]) -> QMenu:
        episodes_menu = QMenu(self)
        for appearance in appearances:
            open_action = episodes_menu.addAction(self.tr("Open {0}").format(appearance.episode_title))
            open_action.triggered.connect(
                lambda _checked, shown=appearance: self.episode_character_requested.emit(
                    shown.episode_id, shown.script_name
                )
            )
        return episodes_menu

    def _confirm_merge(self, kept_character_id: str, merged_character_id: str) -> None:
        characters_by_id = {
            self.characters_model.get_character(row).character_id: self.characters_model.get_character(row)
            for row in range(self.characters_model.rowCount())
        }
        kept_character, merged_character = characters_by_id[kept_character_id], characters_by_id[merged_character_id]
        answer = QMessageBox.question(
            self,
            self.tr("Same character"),
            self.tr("“{0}” and “{1}” are the same character? “{0}” is kept, with both names and descriptions.").format(
                kept_character.name, merged_character.name
            ),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.characters_merge_requested.emit(kept_character_id, merged_character_id)


class ActorComboDelegate(QStyledItemDelegate):
    """The Actor cell is edited with a list of the project's actors ("(no actor)" first)."""

    def __init__(self, characters_model: ProjectCharactersModel, parent: QWidget) -> None:
        super().__init__(parent)
        self._characters_model = characters_model
        self.no_actor_text = ""

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex) -> QWidget:
        actor_combo = QComboBox(parent)
        actor_combo.addItem(self.no_actor_text, "")
        for actor in sorted(self._characters_model.get_actors(), key=lambda listed_actor: listed_actor.name.casefold()):
            actor_combo.addItem(actor.name, actor.actor_id)
        # The choice is applied as soon as it is made.
        actor_combo.activated.connect(lambda _index: self.commitData.emit(actor_combo))
        return actor_combo

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:
        editor.setCurrentIndex(max(editor.findData(index.data(Qt.ItemDataRole.EditRole) or ""), 0))

    def setModelData(self, editor: QWidget, model: QAbstractItemModel, index: QModelIndex) -> None:
        model.setData(index, editor.currentData(), Qt.ItemDataRole.EditRole)
