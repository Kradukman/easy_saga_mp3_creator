"""Characters view of an episode: statistics per character (and per recording setup), the
selected character's lines, and the review areas (similar names, recording setups, shared
lines, group lines) where the user decides who speaks and how it is recorded."""

from PySide6.QtCore import QItemSelection, QModelIndex, QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QMenu,
    QScrollArea,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups

from easy_saga.core.episode.script.character_identity import CharacterDecisions, is_group_name
from easy_saga.core.episode.script.character_suggestions import (
    find_group_lines,
    ProjectNameKnowledge,
    find_shared_line_candidates,
    find_similar_name_pairs,
)
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import list_line_types
from easy_saga.core.episode.script.script_overview import CharacterStats, compute_character_stats, list_occurrences
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.layout_helpers import stack_vertically
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.ui.common.recording_setup_panel import RecordingSetupPanel
from easy_saga.ui.common.search_field import SearchField, SearchProxyModel
from easy_saga.ui.episode.script.character_review.character_stats_model import (
    COLUMN_COUNT,
    LINES_COLUMN,
    NAME_COLUMN,
    CharacterStatsTreeModel,
    SetupRowStats,
)
from easy_saga.ui.common.character_menu import add_character_actions
from easy_saga.ui.episode.script.character_review.group_lines_panel import GroupLinesPanel
from easy_saga.ui.episode.script.script_occurrence_table import ScriptOccurrenceTable
from easy_saga.ui.episode.script.character_review.shared_lines_panel import SharedLinesPanel
from easy_saga.ui.common.similar_names_panel import SimilarNamesPanel

# What is listed for the selected character: what they say and how.
# A character's lines: what they say and the indications given to them.
_CHARACTER_LINE_TYPES = set(list_line_types(lambda line_type: line_type.is_dialog or line_type.is_indication))
_DEFAULT_SPLITTER_SIZES = [650, 450]
_DEFAULT_LIST_SIZES = [300, 300]


class CharacterOverview(DockableArea):
    """Characters table and their lines on the left; review areas on the right.

    Every answer of the user becomes a new CharacterDecisions, sent with
    `character_decisions_requested`; the Script tab applies it (with undo) and calls
    `set_analyzed_script` again.
    """

    line_activated = Signal(int)  # script line index, from the lower table
    character_decisions_requested = Signal(object)  # the new CharacterDecisions
    setup_created = Signal(str, str, str)  # character id, marker, setup name (for the whole project)
    marker_added_to_setup = Signal(str, str, str)  # character id, marker, setup id
    marker_staged = Signal(str, str)  # character id, marker (not a setup)
    character_rename_requested = Signal(str)  # right-click ▸ Rename… on a character
    character_export_requested = Signal(str)  # right-click ▸ Export the lines of… on a character
    character_rename_typed = Signal(str, str)  # old name, new name typed in the characters table
    lines_reassign_requested = Signal(list, str)  # (line indexes, name): lines dragged onto a character
    characters_merge_requested = Signal(str, str)  # merged name, kept name ("Same character")

    def __init__(self, selection: EpisodeSelection) -> None:
        super().__init__("script.characters", has_title_bar=False)
        self._analyzed_script: AnalyzedScript | None = None
        self._character_decisions = CharacterDecisions()
        self._character_stats: list[CharacterStats] = []
        self._recording_setups = EpisodeRecordingSetups()
        self._selection = selection  # the episode's: followed, and changed by the table and the lines
        self._is_following = False  # rows selected to show the selection: not a choice of the user
        self.character_stats_model = CharacterStatsTreeModel()
        self._sort_proxy_model = SearchProxyModel(self, NAME_COLUMN, is_recursive=True)
        self._sort_proxy_model.setSourceModel(self.character_stats_model)
        # The search keeps a character with all its setup rows.
        self._sort_proxy_model.setAutoAcceptChildRows(True)
        self.character_search_field = SearchField()
        self.character_search_field.textChanged.connect(self._on_character_search_changed)
        self.characters_tree = QTreeView()
        self.characters_tree.setModel(self._sort_proxy_model)
        _configure_characters_tree(self.characters_tree)
        self.characters_tree.selectionModel().selectionChanged.connect(self._on_character_selection_changed)
        self.characters_tree.customContextMenuRequested.connect(self._show_character_menu)
        self.character_lines_table = ScriptOccurrenceTable()
        self.character_lines_table.enable_line_dragging()  # onto another character of the table: re-assign
        self.character_lines_table.line_activated.connect(self.line_activated)
        self.character_lines_table.line_selected.connect(self._on_line_selected)
        selection.character_changed.connect(self._follow_character)
        selection.dialog_changed.connect(lambda _dialog_line: self._show_chosen_dialog())
        self.lines_search_field = SearchField()
        self.lines_search_field.textChanged.connect(self._on_lines_search_changed)
        self._build_review_panels()

        characters_splitter = QSplitter(Qt.Orientation.Vertical)
        characters_list = stack_vertically(self.character_search_field, self.characters_tree)
        self.list_area = DockableArea("script.characters.list", content=characters_list)
        lines_list = stack_vertically(self.lines_search_field, self.character_lines_table)
        self.lines_area = DockableArea("script.characters.lines", content=lines_list)
        self.review_area = DockableArea("script.characters.review", content=self._build_review_column())
        characters_splitter.addWidget(self.list_area.home)
        characters_splitter.addWidget(self.lines_area.home)
        remember_splitter_sizes(characters_splitter, "script/characters_lists_splitter_state", _DEFAULT_LIST_SIZES)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(characters_splitter)
        main_splitter.addWidget(self.review_area.home)
        remember_splitter_sizes(main_splitter, "script/characters_splitter_state", _DEFAULT_SPLITTER_SIZES)
        layout = QVBoxLayout(self.area_body)
        spacing.apply_page_margins(layout)
        layout.addWidget(main_splitter)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_analyzed_script(
        self,
        analyzed_script: AnalyzedScript,
        character_decisions: CharacterDecisions,
        project_knowledge: ProjectNameKnowledge = ProjectNameKnowledge(),
    ) -> None:
        """Show the characters of this script, the most talkative first, and what to review.

        The review also uses what the other episodes of the project know about the names.
        """
        self._analyzed_script = analyzed_script
        self._character_decisions = character_decisions
        character_stats = compute_character_stats(analyzed_script)
        self._character_stats = character_stats
        self._selection.follow_characters(analyzed_script.character_names)
        self._refresh_characters_tree()
        self.similar_names_panel.set_similar_pairs(
            find_similar_name_pairs(analyzed_script, character_stats, character_decisions, project_knowledge)
        )
        self.shared_lines_panel.set_candidates(
            find_shared_line_candidates(
                analyzed_script.character_names,
                character_decisions,
                tuple(name for name, _line_count, _episode_title in project_knowledge.line_counts),
            )
        )
        selectable_speakers = tuple(
            name for name in analyzed_script.character_names if not is_group_name(name, character_decisions)
        )
        self.group_lines_panel.set_group_lines(
            find_group_lines(analyzed_script, character_decisions), selectable_speakers
        )
        self.retranslate()

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The recording setups of this episode's characters: child rows, Setup column, setups to review."""
        if recording_setups == self._recording_setups:
            return
        self._recording_setups = recording_setups
        self._refresh_characters_tree()
        suggestion_pairs = [
            (character, suggestion)
            for character in recording_setups.characters
            for suggestion in recording_setups.suggestions_by_character_id.get(character.character_id, ())
        ]
        self.recording_setup_panel.set_suggestions(suggestion_pairs, shows_character_names=True)
        self.retranslate()

    def focus_character_search(self) -> None:
        """Cmd+F in the Characters tab: type to search a character."""
        self.character_search_field.setFocus()
        self.character_search_field.selectAll()

    def select_character(self, row: int) -> None:
        """Select the character on this (sorted) row."""
        self.characters_tree.setCurrentIndex(self._sort_proxy_model.index(row, 0))

    def select_character_named(self, character_name: str) -> bool:
        """Select the character with this name; False when the table does not show them."""
        for row in range(self._sort_proxy_model.rowCount()):
            if self._get_character_name_at(self._sort_proxy_model.index(row, 0)) == character_name:
                self.select_character(row)
                return True
        return False

    def retranslate(self) -> None:
        """Section titles with the number of items to review."""
        self.character_stats_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, COLUMN_COUNT - 1)
        self.character_search_field.setPlaceholderText(self.tr("Search a character"))
        self.lines_search_field.setPlaceholderText(self.tr("Search scene or text"))
        self.similar_names_section.set_title(
            self.tr("Similar names ({0})").format(self.similar_names_panel.pair_count())
        )
        self.recording_setup_section.set_title(
            self.tr("Recording setups ({0})").format(self.recording_setup_panel.suggestion_count())
        )
        self.character_stats_model.normal_voice_title = self.tr("(normal voice)")
        self.shared_lines_section.set_title(
            self.tr("Shared lines ({0})").format(self.shared_lines_panel.candidate_count())
        )
        self.group_lines_section.set_title(self.tr("Group lines ({0})").format(self.group_lines_panel.line_count()))

    # ----- Review areas -----------------------------------------------------

    def _build_review_panels(self) -> None:
        """Create the three review panels and turn their answers into decisions."""
        self.similar_names_panel = SimilarNamesPanel()
        self.similar_names_panel.merge_requested.connect(self.characters_merge_requested)
        self.character_stats_model.character_name_edited.connect(self.character_rename_typed)
        self.character_stats_model.merge_dropped.connect(self.character_rename_typed)  # renamed to the kept name
        self.character_stats_model.lines_dropped.connect(self.lines_reassign_requested)
        self.similar_names_panel.pair_dismissed.connect(
            lambda first_name, second_name: self._request_decisions(
                self._character_decisions.with_dismissed_pair(first_name, second_name)
            )
        )
        self.shared_lines_panel = SharedLinesPanel()
        self.shared_lines_panel.split_requested.connect(
            lambda shared_name, part_names: self._request_decisions(
                self._character_decisions.with_split(shared_name, part_names)
            )
        )
        self.shared_lines_panel.shared_name_dismissed.connect(
            lambda shared_name: self._request_decisions(
                self._character_decisions.with_dismissed_shared_name(shared_name)
            )
        )
        self.group_lines_panel = GroupLinesPanel()
        self.group_lines_panel.line_speakers_chosen.connect(self._on_group_line_speakers_chosen)
        self.recording_setup_panel = RecordingSetupPanel()
        self.recording_setup_panel.setup_created.connect(self.setup_created)
        self.recording_setup_panel.marker_added_to_setup.connect(self.marker_added_to_setup)
        self.recording_setup_panel.marker_staged.connect(self.marker_staged)

    def _build_review_column(self) -> QScrollArea:
        """The three panels in folding sections, in a scrollable column."""
        self.similar_names_section = CollapsibleSection(self.similar_names_panel)
        self.recording_setup_section = CollapsibleSection(self.recording_setup_panel)
        self.shared_lines_section = CollapsibleSection(self.shared_lines_panel)
        self.group_lines_section = CollapsibleSection(self.group_lines_panel)
        review_column = QWidget()
        review_layout = QVBoxLayout(review_column)
        review_layout.setSpacing(spacing.SPACING_M)
        review_sections = (
            self.similar_names_section,
            self.recording_setup_section,
            self.shared_lines_section,
            self.group_lines_section,
        )
        for review_section in review_sections:
            review_layout.addWidget(review_section)
        review_layout.addStretch()
        review_scroll_area = QScrollArea()
        review_scroll_area.setWidgetResizable(True)
        review_scroll_area.setWidget(review_column)
        return review_scroll_area

    def _on_group_line_speakers_chosen(self, line_indexes: list[int], speaker_names: tuple[str, ...]) -> None:
        """Give these group lines to the chosen characters."""
        script_lines = self._analyzed_script.loaded_script.lines
        line_choices = [(line_index, script_lines[line_index].text, speaker_names) for line_index in line_indexes]
        self._request_decisions(self._character_decisions.with_line_speakers(line_choices))

    def _request_decisions(self, new_decisions: CharacterDecisions) -> None:
        self.character_decisions_requested.emit(new_decisions)

    # ----- Characters table -------------------------------------------------

    def _refresh_characters_tree(self) -> None:
        """Characters with their setup rows, the most talkative first; the selected character stays selected."""
        self.character_stats_model.set_character_stats(self._character_stats, self._build_setup_rows_by_name())
        self.characters_tree.sortByColumn(LINES_COLUMN, Qt.SortOrder.DescendingOrder)
        self.characters_tree.expandAll()  # the only children are the setups: always shown
        self._show_chosen_character()  # lists its lines again

    def _get_selected_character_name(self) -> str:
        """The character of the current row, also when it is one of their setup rows ("" without one)."""
        current_index = self.characters_tree.currentIndex()
        if not current_index.isValid():
            return ""
        character_index = current_index.parent() if current_index.parent().isValid() else current_index
        return self._get_character_name_at(character_index.siblingAtColumn(0))

    def _build_setup_rows_by_name(self) -> dict[str, list[SetupRowStats]]:
        """For each speaking name whose global character has setups: normal voice, then each setup."""
        setup_rows_by_name = {}
        for character_stats in self._character_stats:
            character = find_project_character(self._recording_setups.characters, character_stats.name)
            if character is None or not character.recording_setups:
                continue
            character_lines = self._recording_setups.lines_by_character_id.get(character.character_id, ())
            setups = (("", ""), *((setup.setup_id, setup.name) for setup in character.recording_setups))
            setup_rows_by_name[character_stats.name] = [
                _build_setup_row(setup_id, setup_name, character_lines) for setup_id, setup_name in setups
            ]
        return setup_rows_by_name

    def _on_character_selection_changed(self, selected: QItemSelection, _deselected: QItemSelection) -> None:
        """List the dialog and indications of the selected character (or of one of their setups)."""
        if self._is_following or self._analyzed_script is None or selected.isEmpty():
            return
        source_index = self._sort_proxy_model.mapToSource(selected.indexes()[0])
        character_name = self.character_stats_model.get_character_name_at(source_index)
        self._show_lines(character_name, self.character_stats_model.get_setup_id_at(source_index))
        self._selection.choose_character(character_name)

    def _follow_character(self, character_name: str) -> None:
        if character_name != self._get_selected_character_name():  # else chosen here (maybe on a setup row)
            self._show_chosen_character()

    def _show_chosen_character(self) -> None:
        """The episode's chosen character in the table, with their lines (also when the search hides them)."""
        character_name = self._selection.character_name
        if not character_name or not self.select_character_named(character_name):
            self.characters_tree.selectionModel().clear()
            self._show_lines(character_name)

    def _show_chosen_dialog(self) -> None:
        """Its line selected (a line of no dialog, an indication, may be selected when none is chosen)."""
        dialog_line = self._selection.dialog_line
        self._is_following = True
        if dialog_line is not None:
            self.character_lines_table.select_lines(dialog_line.line_index, dialog_line.last_line_index)
        elif self._selection.has_dialog_at(self.character_lines_table.get_selected_line_indexes()):
            self.character_lines_table.clearSelection()
        self._is_following = False

    def _on_line_selected(self, line_index: int) -> None:
        if not self._is_following:
            self._selection.choose_dialog_at(line_index)

    def _on_character_search_changed(self, search_text: str) -> None:
        """Qt moves the selection when the selected row is hidden: the chosen character stays."""
        self._is_following = True
        self._sort_proxy_model.set_search_text(search_text)
        self._is_following = False
        self._follow_character(self._selection.character_name)

    def _on_lines_search_changed(self, search_text: str) -> None:
        self.character_lines_table.set_filter_text(search_text)
        self._show_chosen_dialog()

    def _show_lines(self, character_name: str, setup_id: str | None = None) -> None:
        """The character's lines (those of a setup, when given), the chosen dialog selected."""
        if self._analyzed_script is None or not character_name:
            self.character_lines_table.set_occurrences([])
            return
        setup_names_by_line = self._map_setup_names_by_line(character_name)
        occurrences = list_occurrences(self._analyzed_script, _CHARACTER_LINE_TYPES, speaker_name=character_name)
        if setup_id is not None:
            setup_line_indexes = self._list_setup_line_indexes(character_name, setup_id)
            occurrences = [occurrence for occurrence in occurrences if occurrence.line_index in setup_line_indexes]
        self.character_lines_table.set_occurrences(occurrences, setup_names_by_line)
        self._show_chosen_dialog()

    def _list_character_lines(self, character_name: str) -> tuple[CharacterLine, ...]:
        character = find_project_character(self._recording_setups.characters, character_name)
        if character is None:
            return ()
        return self._recording_setups.lines_by_character_id.get(character.character_id, ())

    def _map_setup_names_by_line(self, character_name: str) -> dict[int, str]:
        """Script line -> setup name of its speech, for a character with setups (empty otherwise)."""
        character = find_project_character(self._recording_setups.characters, character_name)
        if character is None or not character.recording_setups:
            return {}
        setup_names_by_id = {setup.setup_id: setup.name for setup in character.recording_setups}
        setup_names_by_line = {}
        for character_line in self._list_character_lines(character_name):
            setup_name = setup_names_by_id.get(character_line.setup_id, self.tr("normal voice"))
            for line_index in range(character_line.first_line_index, character_line.last_line_index + 1):
                setup_names_by_line[line_index] = setup_name
        return setup_names_by_line

    def _list_setup_line_indexes(self, character_name: str, setup_id: str) -> set[int]:
        """Script lines of the speeches recorded with this setup ("" for the normal voice)."""
        return {
            line_index
            for character_line in self._list_character_lines(character_name)
            if character_line.setup_id == setup_id
            for line_index in range(character_line.first_line_index, character_line.last_line_index + 1)
        }

    def get_current_character_name(self) -> str:
        """The character of the current row of the characters table ("" without one, or on a setup row)."""
        current_index = self.characters_tree.currentIndex()
        if not current_index.isValid() or current_index.parent().isValid():
            return ""
        return self._get_character_name_at(current_index)

    def _get_character_name_at(self, proxy_index: QModelIndex) -> str:
        return self.character_stats_model.get_character_name_at(self._sort_proxy_model.mapToSource(proxy_index))

    def _show_character_menu(self, menu_position: QPoint) -> None:
        """Right-click on a character: split, mark as group, or undo earlier decisions."""
        clicked_index = self.characters_tree.indexAt(menu_position)
        if not clicked_index.isValid() or clicked_index.parent().isValid():
            return  # the menu is about a character, not one of its setups
        character_name = self._get_character_name_at(clicked_index)
        character_menu = QMenu(self)
        # Merging = renaming to the kept name: the window asks once, then merges in every episode.
        add_character_actions(
            character_menu,
            character_name,
            self._analyzed_script.character_names,
            self.character_rename_requested.emit,
            self.character_rename_typed.emit,
            self.character_export_requested.emit,
        )
        character_menu.addSeparator()
        character_menu.addAction(self.tr("Split…"), lambda: self._add_shared_line_candidate(character_name))
        if not is_group_name(character_name, self._character_decisions):
            character_menu.addAction(
                self.tr("Is a group"),
                lambda: self._request_decisions(self._character_decisions.with_group_name(character_name)),
            )
        self._add_undo_actions(character_menu, character_name)
        show_menu(character_menu, self.characters_tree.viewport().mapToGlobal(menu_position))

    def _add_undo_actions(self, character_menu: QMenu, character_name: str) -> None:
        """Undo merge / split / group choices that concern this character, when there are some."""
        decisions = self._character_decisions
        if any(kept_name == character_name for _variant, kept_name in decisions.merged_names):
            character_menu.addAction(
                self.tr("Undo merge"), lambda: self._request_decisions(decisions.without_merges_into(character_name))
            )
        for shared_name, part_names in decisions.split_names:
            if character_name in part_names:
                character_menu.addAction(
                    self.tr("Undo split of “{0}”").format(shared_name),
                    lambda name=shared_name: self._request_decisions(decisions.without_split(name)),
                )
        group_line_indexes = {
            line_index for line_index, _text, speakers in decisions.line_speakers if character_name in speakers
        }
        if group_line_indexes:
            character_menu.addAction(
                self.tr("Undo group line choices"),
                lambda: self._request_decisions(decisions.without_line_speakers(group_line_indexes)),
            )

    def _add_shared_line_candidate(self, character_name: str) -> None:
        """Right-click > Split…: open the shared lines area on this name."""
        self.shared_lines_panel.add_candidate(character_name)
        self.shared_lines_section.header_button.setChecked(True)
        self.retranslate()


def _build_setup_row(setup_id: str, setup_name: str, character_lines: tuple[CharacterLine, ...]) -> SetupRowStats:
    """Lines and words of one setup ("" = normal voice) in this episode."""
    setup_lines = [character_line for character_line in character_lines if character_line.setup_id == setup_id]
    word_count = sum(len(character_line.dialog_text.split()) for character_line in setup_lines)
    return SetupRowStats(setup_id, setup_name, len(setup_lines), word_count)


def _configure_characters_tree(characters_tree: QTreeView) -> None:
    """Whole-row selection, sortable headers, compact columns, right-click menu, drag a character onto another."""
    attach_table_behavior(characters_tree)
    # Double-click a name to rename the character (Enter renames it everywhere); the setups are always shown.
    characters_tree.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
    characters_tree.setExpandsOnDoubleClick(False)
    characters_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    # Drag a character onto another one: the same character (the window asks once, then merges everywhere).
    characters_tree.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
    characters_tree.setDropIndicatorShown(True)
