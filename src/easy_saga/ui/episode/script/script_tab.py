"""One episode of the project: its script in the editor (the default) or colored by type, its lists and characters.

The tab holds the state of one `Episode` (analysis, the user's corrections and decisions,
layout) and gives it back with `get_episode()`; the project saves it. Scripts dropped
or chosen with the button are passed on (`script_files_chosen`): the episode tabs
decide which episode receives them.
"""

import threading
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QKeySequence, QShowEvent, QTextCursor, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.script.loading.script_loader import (
    SUPPORTED_SCRIPT_EXTENSIONS,
    is_supported_script_file,
)
from easy_saga.core.episode.script.analysis.ai_type_refinement import build_user_type_examples, count_ai_typed_segments
from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.project.project_model import (
    Episode,
    EpisodeSource,
    build_corrected_script,
    build_empty_episode,
)
from easy_saga.core.project.project_storage import build_episode_source
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.core.episode.script.character_highlight import (
    HighlightRange,
    find_cue_segment,
    find_next_cue_line,
    list_cue_highlight_ranges,
    move_ranges_to_elements,
)
from easy_saga.core.episode.script.character_rename import (
    contains_name,
    match_case_style,
    rename_in_character_decisions,
    rename_names_in_text,
)
from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
    ProjectNameKnowledge,
    list_merged_variants,
    without_unused_merges,
)
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.fountain_writer import save_fountain_file
from easy_saga.core.episode.script.editing.script_export import list_scene_titles, select_character_elements, select_scene_elements
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import (
    analyze_script_elements,
    build_script_elements,
    list_element_source_positions,
)
from easy_saga.core.episode.script.script_overview import ScriptOccurrence, list_scenes, list_occurrences
from easy_saga.core.episode.script.script_structure import (
    ScriptStructure,
    StructureDecisions,
    build_script_structure,
    find_speech_at_line,
    reanchor_structure_decisions,
    remap_structure_decisions,
    with_current_line_texts,
)
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection, remove_corrections_overlapping
from easy_saga.core.episode.script.editing.page_layouts import CUSTOM_LAYOUT_KEY_PREFIX, ScriptPageLayout, with_type_formats
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.common.ai_models import (
    are_ai_models_downloaded,
    get_shared_ai_models,
    is_ai_analysis_enabled,
    run_ai_type_refinement,
)
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.episode.script.character_rename_menu import add_character_rename_actions
from easy_saga.ui.episode.script.character_review.character_overview import CharacterOverview
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.editor.script_editor_toolbar import ScriptEditorToolbar
from easy_saga.ui.episode.script.script_highlighter import ScriptHighlighter
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar
from easy_saga.ui.episode.script.script_find_bar import ScriptFindBar
from easy_saga.ui.episode.script.editor.pdf_export import save_pdf_file
from easy_saga.ui.episode.script.layout_saving import LayoutSavePlan, plan_layout_save
from easy_saga.ui.episode.script.script_export_dialog import (
    CHARACTER,
    FOUNTAIN_FORMAT,
    SCENES,
    WHOLE_SCRIPT,
    ExportChoice,
    ScriptExportDialog,
)
from easy_saga.ui.episode.script.script_formatting import ScriptFormatting
from easy_saga.ui.episode.script.script_navigator import ScriptNavigator
from easy_saga.ui.episode.script.script_occurrence_table import ScriptOccurrenceTable
from easy_saga.ui.episode.script.script_structure_menu import add_structure_actions
from easy_saga.ui.episode.script.script_text_view import LineRange, ScriptTextView
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW, TO_CHECK_VIEW, VIEW_KEYS, ScriptViewSelector

_LAST_SCRIPT_FOLDER_SETTING = "script/last_folder"
_NAVIGATOR_VISIBLE_SETTING = "script/navigator_visible"
_SPLITTER_STATE_SETTING = "script/splitter_state"
_DEFAULT_SPLITTER_SIZES = [220, 880]
_FOUNTAIN_EXTENSION = ".fountain"
_PDF_EXTENSION = ".pdf"
_TOP_THIRD_SCROLL_PASSES = 3
# How the full script is shown: the editor, the editor read-only without line types, or the
# original text colored by type (where the types are corrected).
EDIT_MODE = "edit"
READ_MODE = "read"
ORIGINAL_MODE = "original"
# Dashed outline shown while a valid file is dragged over the tab.
_DROP_HIGHLIGHT_STYLE = "#ScriptTab { border: 2px dashed palette(highlight); border-radius: 6px; }"


class ScriptTab(QWidget):
    """One episode: the script editor (default), its read view or the original text, the type lists and characters."""

    ai_analysis_requested = Signal()  # the user clicked the "download the AI models" link
    episode_changed = Signal()  # something saved in the project changed (text, analysis, decisions, layout)
    script_files_chosen = Signal(list)  # list[Path]: script files dropped or chosen with the button
    layout_editing_requested = Signal(object, bool)  # (layout, is_new), from the layout list
    character_color_chosen = Signal(str, str)  # character name, own highlight color ("" for the selection colors)
    highlight_settings_requested = Signal()  # the navigator's right-click ▸ Highlight colors…
    character_rename_requested = Signal(str)  # "Rename…" on a character: rename it everywhere (asked by the window)
    character_rename_typed = Signal(str, str)  # old name, new name typed in place: rename everywhere
    characters_merge_requested = Signal(str, str)  # merged name, kept name: the other episodes and the project follow

    def __init__(self, episode: Episode | None = None) -> None:
        super().__init__()
        self.setObjectName("ScriptTab")
        # Needed for the stylesheet border to be painted on a plain QWidget.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAcceptDrops(True)
        self._latest_requested_script_path: Path | None = None
        # Result of the rules, of the rules + AI (the automatic analysis), the user's corrections
        # and decisions, and everything combined (shown everywhere).
        self._rule_based_script: AnalyzedScript | None = None
        self._automatic_script: AnalyzedScript | None = None
        self._type_corrections: list[TypeCorrection] = []
        self._character_decisions = CharacterDecisions()
        self._structure_decisions = StructureDecisions()
        self._analyzed_script: AnalyzedScript | None = None
        self._structure = ScriptStructure()
        # What the other episodes of the project know about the names (for the name suggestions).
        self._project_knowledge = ProjectNameKnowledge()
        self._current_view_key = SCRIPT_VIEW
        # A "Save layout" waiting for the popup to save the layout (None when there is none).
        self._pending_layout_save: LayoutSavePlan | None = None
        # Cue lines picked with Shift-click in the script area (analysis line indexes).
        self._picked_line_indexes: set[int] = set()
        # New texts of the lines just renamed, so an edited script's decisions follow them (see _rewrite_elements).
        self._renamed_line_texts: dict[int, str] = {}
        # What the project saves about the episode besides its analysis.
        self._episode_id = ""
        self._title = ""
        self._source: EpisodeSource | None = None
        self._export_path = ""
        self._display_mode = EDIT_MODE
        self._is_text_edited = False  # the analysis now comes from the editor
        self.undo_stack = QUndoStack(self)
        self._ai_cancel_event: threading.Event | None = None
        self._ai_progress_signals = ProgressSignals()
        self._ai_progress_signals.progress_changed.connect(self._on_ai_progress)
        self._build_widgets()
        self._update_colors()
        self.load_episode(episode or build_empty_episode(self.tr("Untitled")))
        self.retranslate()

    # ----- Public API -------------------------------------------------------

    def load_episode(self, episode: Episode) -> None:
        """Show a saved episode as it was: nothing is analyzed again."""
        self._latest_requested_script_path = None  # a script still loading is not shown
        self._episode_id = episode.episode_id
        self._title = episode.title
        self._source = episode.source
        self._export_path = episode.export_path
        self._rule_based_script = episode.rule_based_script
        self._automatic_script = episode.automatic_script
        self._type_corrections = list(episode.type_corrections)
        self._character_decisions = episode.character_decisions
        self._structure_decisions = episode.structure_decisions
        self._is_text_edited = episode.is_text_edited
        self._analyzed_script = build_corrected_script(episode)
        self.undo_stack.clear()
        self.editor_toolbar.select_page_layout(episode.page_layout_key)
        self.script_formatting.set_formatting(episode.formatting)
        self._apply_page_layout()
        self._show_new_script()

    def get_episode(self) -> Episode:
        """Everything the project saves about this episode, as it is now."""
        return Episode(
            episode_id=self._episode_id,
            title=self._title,
            rule_based_script=self._rule_based_script,
            automatic_script=self._automatic_script,
            type_corrections=tuple(self._type_corrections),
            character_decisions=self._character_decisions,
            structure_decisions=self._structure_decisions,
            is_text_edited=self._is_text_edited,
            source=self._source,
            page_layout_key=self.editor_toolbar.get_page_layout().key,
            export_path=self._export_path,
            formatting=self.script_formatting.formatting,
        )

    def get_title(self) -> str:
        return self._title

    def set_title(self, title: str) -> None:
        """Rename the episode (shown on its tab)."""
        if title and title != self._title:
            self._title = title
            self.episode_changed.emit()

    def is_empty(self) -> bool:
        """True for an episode with no script yet (an imported script can go there)."""
        is_editor_shown = self._display_mode != ORIGINAL_MODE
        has_no_text = not self.script_editor.get_elements() if is_editor_shown else not self._analyzed_script.classified_lines
        return self._source is None and self._latest_requested_script_path is None and has_no_text

    def set_custom_layouts(self, custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own layouts of the project, offered in the layout list."""
        self.editor_toolbar.set_custom_layouts(custom_layouts)
        self._apply_page_layout()

    def set_project_name_knowledge(self, project_knowledge: ProjectNameKnowledge) -> None:
        """What the other episodes know: their names and merges feed this episode's suggestions."""
        if project_knowledge == self._project_knowledge:
            return  # nothing new: the review is not rebuilt
        self._project_knowledge = project_knowledge
        self.character_overview.set_analyzed_script(self._analyzed_script, self._character_decisions, project_knowledge)
        self.script_editor.set_character_names(self._list_proposed_character_names())

    def set_highlight_own_colors(self, own_colors: dict[str, str]) -> None:
        """The highlight colors the user gave to characters (from the project; names of any episode)."""
        self.character_panel.set_own_colors(own_colors)

    def set_highlight_slot_colors(self, slot_colors: list[str]) -> None:
        """The selection colors of the settings changed."""
        self.character_panel.set_slot_colors(slot_colors)

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The recording setups of this episode's characters (shown in its Characters view, and formatted cues)."""
        self.character_overview.set_recording_setups(recording_setups)
        self.script_formatting.set_recording_setups(recording_setups)

    def show_page_layout(self, layout_key: str) -> None:
        """Use this layout for the episode (e.g. a layout the user just created, maybe from the episode's formatting)."""
        if self._pending_layout_save is not None:
            self._finish_layout_save()  # the formatting is in the layout now
        elif layout_key != self.editor_toolbar.get_page_layout().key:
            self.script_formatting.reset_type_formats()  # given up by choosing another layout
        self.editor_toolbar.select_page_layout(layout_key)
        self._apply_page_layout()
        self.episode_changed.emit()

    def show_character(self, character_name: str) -> None:
        """Show the Characters view with this character selected (from the project's Characters tab)."""
        self._current_view_key = ScriptElementType.CHARACTER.value
        self.view_selector.select_view(self._current_view_key)
        self.view_pages.setCurrentWidget(self.character_overview)
        self.character_overview.select_character_named(character_name)

    def show_view(self, view_key: str) -> None:
        """Show the full script or one list (VIEW_KEYS), as its view button does (e.g. from the project tree)."""
        self.view_selector.select_view(view_key)
        self._on_view_selected(view_key)

    def list_scenes(self) -> list[tuple[str, int]]:
        """(title, line index) of each scene of the script, in order (for the project tree)."""
        if self._analyzed_script is None:
            return []
        return [(scene.title, scene.line_index) for scene in list_scenes(self._analyzed_script)]

    def go_to_line(self, line_index: int) -> None:
        """Show this line of the analysis (in the editor or the read view), e.g. from the Characters tab."""
        self._go_to_script_line(line_index)

    def flush_pending_edits(self) -> None:
        """Take into account what was typed in the last 0.5 s (before saving)."""
        self.script_editor.flush_pending_change()

    def choose_script_files(self) -> None:
        """Ask the user for script files with a file dialog; they are passed on to the episode tabs."""
        start_folder = QSettings().value(_LAST_SCRIPT_FOLDER_SETTING, "")
        extensions_pattern = " ".join(f"*.{extension}" for extension in SUPPORTED_SCRIPT_EXTENSIONS)
        chosen_paths, _selected_filter = QFileDialog.getOpenFileNames(
            self,
            self.tr("Import scripts"),
            start_folder,
            self.tr("Scripts ({0})").format(extensions_pattern),
        )
        if chosen_paths:
            self.script_files_chosen.emit([Path(chosen_path) for chosen_path in chosen_paths])

    def open_script_file(self, script_path: Path) -> None:
        """Load `script_path` in the background and display it when ready, as the script of this episode."""
        QSettings().setValue(_LAST_SCRIPT_FOLDER_SETTING, str(script_path.parent))
        self._latest_requested_script_path = script_path
        self.file_name_label.setText(self.tr("Loading {0}…").format(script_path.name))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        load_task = BackgroundTask(_import_script_file, script_path)
        load_task.signals.succeeded.connect(partial(self._on_script_loaded, script_path))
        load_task.signals.failed.connect(partial(self._on_script_load_failed, script_path))
        load_task.start()

    # ----- Widgets and translations -----------------------------------------

    def _build_widgets(self) -> None:
        """Create the script page, then the info row below it (source, AI, format, edit hint)."""
        self.file_name_label = QLabel()
        self.format_summary_label = QLabel()
        self.ai_status_label = QLabel()
        self.ai_status_label.linkActivated.connect(lambda _link: self.ai_analysis_requested.emit())
        self.edit_hint_label = QLabel()
        self.edit_hint_label.setEnabled(False)  # greyed: a hint, not information

        info_layout = QHBoxLayout()
        info_layout.addWidget(self.file_name_label, stretch=1)
        info_layout.addWidget(self.ai_status_label)
        info_layout.addWidget(self.format_summary_label)
        info_layout.addWidget(self.edit_hint_label)

        self.script_text_view = ScriptTextView()
        self.script_text_view.type_change_requested.connect(self._on_type_change_requested)
        self.script_text_view.type_reset_requested.connect(self._on_type_reset_requested)
        self.script_text_view.edit_requested.connect(self._on_edit_requested)
        self.script_text_view.read_requested.connect(self._on_read_requested)
        self.show_original_action = QAction(self, checkable=True)
        self.show_original_action.triggered.connect(self._on_show_original_triggered)
        self.script_text_view.add_context_menu_actions([self.show_original_action, *self._build_undo_actions()])
        self.script_text_view.set_context_menu_extender(self._add_structure_actions_at_line)
        self.script_text_view.cue_pick_requested.connect(self._toggle_picked_line)
        self.script_text_view.line_clicked.connect(self._on_line_clicked)
        self.script_text_view.picks_clear_requested.connect(self._clear_picked_lines)
        self.script_highlighter = ScriptHighlighter(self.script_text_view.document())

        # View buttons and the editor toolbar, then the editor (default), the original text or a list.
        self.script_page = self._build_script_page()

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(self.script_page, stretch=1)
        main_layout.addLayout(info_layout)

    def _build_script_page(self) -> QWidget:
        """The feature's tabs and the tools row (☰, editor toolbar) on top; below, the navigator next to the chosen tab."""
        self.view_selector = ScriptViewSelector()
        self.view_selector.view_selected.connect(self._on_view_selected)
        self.navigator_button = QToolButton(checkable=True, checked=True, autoRaise=True)
        self.navigator_button.setText("☰")
        self.navigator_button.toggled.connect(self._on_navigator_toggled)
        self._build_find_actions()
        self._build_editor()
        self.navigator = ScriptNavigator()
        self.scene_panel = self.navigator.scene_panel
        self.scene_panel.scene_activated.connect(self._go_to_script_line)
        self.scene_panel.hide_requested.connect(lambda: self.set_navigator_shown(False))
        self.scene_panel.scenes_export_requested.connect(self._export_scenes)
        self.character_panel = self.navigator.character_panel
        self.character_panel.highlight_changed.connect(self._apply_character_highlight)
        self.character_panel.character_color_chosen.connect(self.character_color_chosen)
        self.character_panel.highlight_settings_requested.connect(self.highlight_settings_requested)
        self.character_panel.hide_requested.connect(lambda: self.set_navigator_shown(False))
        self.character_panel.character_clicked.connect(self._go_to_next_line_of_character)
        self.character_panel.character_rename_requested.connect(self.character_rename_requested)
        self.character_panel.character_export_requested.connect(self._export_character)
        self.script_text_view.verticalScrollBar().valueChanged.connect(self._on_script_scrolled)
        self.character_overview = CharacterOverview()
        self.character_overview.line_activated.connect(self._go_to_script_line)
        self.character_overview.character_decisions_requested.connect(self._on_character_decisions_requested)
        self.character_overview.character_rename_requested.connect(self.character_rename_requested)
        self.character_overview.character_export_requested.connect(self._export_character)
        self.character_overview.character_rename_typed.connect(self.character_rename_typed)
        self.character_overview.characters_merge_requested.connect(self._merge_characters)
        self.character_overview.character_lines_table.set_lines_menu_extender(self._add_character_actions_for_rows)
        self.occurrence_table = ScriptOccurrenceTable()
        self.occurrence_table.line_activated.connect(self._go_to_script_line)
        self.occurrence_table.set_lines_menu_extender(self._add_list_row_actions)
        self.occurrence_table.speaker_edited.connect(self._on_speaker_edited)
        self.character_overview.character_lines_table.speaker_edited.connect(self._on_speaker_edited)
        self.occurrence_page = self._build_occurrence_page()

        # The full script, the characters view, or one shared table (with its search) for the other lists.
        self.view_pages = QStackedWidget()
        for view_page in (self.script_text_view, self.character_overview, self.occurrence_page, self.script_editor):
            self.view_pages.addWidget(view_page)
        self.view_pages.currentChanged.connect(self._on_view_page_changed)

        self.navigator_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.navigator_splitter.addWidget(self.navigator)
        self.navigator_splitter.addWidget(self._build_script_area())
        self.navigator_splitter.setCollapsible(0, False)  # hidden with the ☰ button, not by dragging
        self.navigator_splitter.setStretchFactor(1, 1)
        self.navigator_splitter.splitterMoved.connect(self._save_navigator_layout)
        self._restore_navigator_layout()

        script_page = QWidget()
        script_page_layout = QVBoxLayout(script_page)
        script_page_layout.setContentsMargins(0, 0, 0, 0)
        script_page_layout.addWidget(self.view_selector)
        # Above the splitter, so the navigator starts at the same height as the script text.
        script_page_layout.addWidget(self._build_script_tools_row())
        script_page_layout.addWidget(self.navigator_splitter, stretch=1)
        self._update_navigator_visibility()
        return script_page

    def _build_script_area(self) -> QWidget:
        """Right of the navigator: the formatting toolbar and the find bar (top right) above the chosen tab."""
        self.find_bar = ScriptFindBar()
        self.find_bar_row = QWidget()
        find_bar_layout = QHBoxLayout(self.find_bar_row)
        find_bar_layout.setContentsMargins(0, 0, 0, 0)
        find_bar_layout.addWidget(self.text_format_toolbar)  # formatting on the left, search on the right
        find_bar_layout.addStretch()
        find_bar_layout.addWidget(self.find_bar)
        script_area = QWidget()
        script_area_layout = QVBoxLayout(script_area)
        script_area_layout.setContentsMargins(0, 0, 0, 0)
        script_area_layout.setSpacing(0)
        script_area_layout.addWidget(self.find_bar_row)
        script_area_layout.addWidget(self.view_pages, stretch=1)
        return script_area

    def _build_occurrence_page(self) -> QWidget:
        """The list tabs (Scenes, Dialog…): a search field (one search text per tab) above the shared table."""
        self._list_search_texts: dict[str, str] = {}
        self.list_search_field = SearchField()
        self.list_search_field.textChanged.connect(self._on_list_search_changed)
        occurrence_page = QWidget()
        occurrence_layout = QVBoxLayout(occurrence_page)
        occurrence_layout.setContentsMargins(0, 0, 0, 0)
        occurrence_layout.addWidget(self.list_search_field)
        occurrence_layout.addWidget(self.occurrence_table, stretch=1)
        return occurrence_page

    def _on_list_search_changed(self, search_text: str) -> None:
        self._list_search_texts[self._current_view_key] = search_text
        self.occurrence_table.set_filter_text(search_text)

    def _build_find_actions(self) -> None:
        """Cmd+F: the find bar on the Script tab, the search field of the shown list tab elsewhere."""
        self.find_action = QAction(self)
        self.find_action.setShortcut(QKeySequence.StandardKey.Find)
        self.find_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.find_action.triggered.connect(self._on_find_triggered)
        self.addAction(self.find_action)

    def _on_find_triggered(self) -> None:
        shown_page = self.view_pages.currentWidget()
        if shown_page is self.occurrence_page:
            self.list_search_field.setFocus()
            self.list_search_field.selectAll()
        elif shown_page is self.character_overview:
            self.character_overview.focus_character_search()
        else:
            self.find_bar.focus_search()

    def _build_script_tools_row(self) -> QWidget:
        """The row of the Script tab: ☰ (navigator), then the editor toolbar when the editor is shown."""
        self.script_tools_row = QWidget()
        tools_layout = QHBoxLayout(self.script_tools_row)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.addWidget(self.navigator_button)
        tools_layout.addWidget(self.editor_toolbar, stretch=1)
        tools_layout.addStretch()  # keeps the ☰ on the left when the editor toolbar is hidden
        return self.script_tools_row

    def _build_editor(self) -> None:
        """The editor and its toolbar (type, layout, font)."""
        self.script_editor = ScriptEditor()
        self.editor_toolbar = ScriptEditorToolbar()
        self.script_editor.set_script_font(self.editor_toolbar.get_script_font())
        self.script_editor.set_context_menu_extender(self._add_structure_actions_at_element)
        self.editor_toolbar.element_type_chosen.connect(self.script_editor.set_current_type)
        self.editor_toolbar.page_layout_changed.connect(self._on_page_layout_changed)
        self.editor_toolbar.layout_editing_requested.connect(self._on_layout_editing_requested)
        self.editor_toolbar.script_font_changed.connect(self.script_editor.set_script_font)
        self.editor_toolbar.layout_save_requested.connect(self._on_layout_save_requested)
        self.editor_toolbar.layout_changes_reset_requested.connect(self._on_layout_changes_reset_requested)
        self._build_formatting()
        self.script_editor.current_type_changed.connect(self.editor_toolbar.show_current_type)
        self.script_editor.elements_changed.connect(self._on_editor_elements_changed)
        self.script_editor.cue_pick_requested.connect(self._on_editor_cue_pick_requested)
        self.script_editor.line_clicked.connect(self._on_editor_line_clicked)
        self.script_editor.picks_clear_requested.connect(self._clear_picked_lines)
        self.script_editor.read_requested.connect(self._on_read_requested)
        self.script_editor.edit_requested.connect(self._on_editor_edit_requested)
        self.script_editor.set_read_only_menu_actions([self.show_original_action])

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        elif event.type() == QEvent.Type.PaletteChange:
            # Light/dark switch: pick the colors readable on the new background.
            self._update_colors()
        super().changeEvent(event)

    def _update_colors(self) -> None:
        """Apply the type colors of the current light/dark palette to the script text."""
        self.script_highlighter.update_colors(self.palette())

    # ----- Views and navigation ---------------------------------------------

    def _on_view_selected(self, view_key: str) -> None:
        """Show the full script, the characters, or the list of one element type."""
        self._current_view_key = view_key
        if view_key == SCRIPT_VIEW:
            self.view_pages.setCurrentWidget(self.script_text_view if self._display_mode == ORIGINAL_MODE else self.script_editor)
        elif view_key == ScriptElementType.CHARACTER.value:
            self.view_pages.setCurrentWidget(self.character_overview)
        else:
            self.occurrence_table.set_occurrences(self._list_view_occurrences(view_key))
            self.list_search_field.setText(self._list_search_texts.get(view_key, ""))  # each tab its own search
            self.list_search_field.setPlaceholderText(self._get_list_search_placeholder(view_key))
            self.view_pages.setCurrentWidget(self.occurrence_page)

    def _get_list_search_placeholder(self, view_key: str) -> str:
        if view_key == ScriptElementType.SCENE.value:
            return self.tr("Search a scene")
        if view_key == ScriptElementType.DIALOG.value:
            return self.tr("Search scene, character or text")
        return self.tr("Search")

    def _list_view_occurrences(self, view_key: str) -> list[ScriptOccurrence]:
        """Segments shown by a list view ("to_check" = doubtful segments of any type)."""
        if self._analyzed_script is None:
            return []
        if view_key == TO_CHECK_VIEW:
            return list_occurrences(self._analyzed_script, only_doubtful=True)
        return list_occurrences(self._analyzed_script, {ScriptElementType(view_key)})

    def _count_items_per_view(self, analyzed_script: AnalyzedScript) -> dict[str, int]:
        """Number of items each view would list, shown on its button."""
        counts_by_view = {
            view_key: len(self._list_view_occurrences(view_key))
            for view_key in VIEW_KEYS
            if view_key not in (SCRIPT_VIEW, ScriptElementType.CHARACTER.value)
        }
        counts_by_view[ScriptElementType.CHARACTER.value] = len(analyzed_script.character_names)
        return counts_by_view

    def _go_to_next_line_of_character(self, character_name: str) -> None:
        """A name clicked in the navigator: the character's next cue after the cursor (the first one at the end)."""
        if self._analyzed_script is None:
            return
        next_line_index = find_next_cue_line(self._analyzed_script, character_name, self._get_current_script_line())
        if next_line_index is not None:
            self._go_to_script_line(next_line_index, is_focus_moved=False)  # clicks can go on in the list
            _scroll_cursor_to_top_third(self.view_pages.currentWidget())  # its dialog shows below it

    def _get_current_script_line(self) -> int:
        """The analysis line of the cursor, in the original text or in the editor."""
        if self._display_mode == ORIGINAL_MODE:
            return self.script_text_view.textCursor().blockNumber()
        element_index = self.script_editor.get_current_element_index()
        if self._is_text_edited:
            return element_index  # the editor's elements are the analysis lines
        element_positions = list_element_source_positions(self._analyzed_script)
        return element_positions[element_index][0] if element_index < len(element_positions) else -1

    def _go_to_script_line(self, line_index: int, is_focus_moved: bool = True) -> None:
        """Show the full script, scrolled to this line, with the line selected (and focused unless asked)."""
        self._current_view_key = SCRIPT_VIEW
        self.view_selector.select_view(SCRIPT_VIEW)
        if self._display_mode != ORIGINAL_MODE:
            self.view_pages.setCurrentWidget(self.script_editor)
            self.script_editor.go_to_element(self._find_element_index(line_index))
            if is_focus_moved:
                self.script_editor.setFocus()
            return
        self.view_pages.setCurrentWidget(self.script_text_view)
        line_block = self.script_text_view.document().findBlockByNumber(line_index)
        line_cursor = QTextCursor(line_block)
        line_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        self.script_text_view.setTextCursor(line_cursor)
        self.script_text_view.centerCursor()
        if is_focus_moved:
            self.script_text_view.setFocus()

    def _list_proposed_character_names(self) -> tuple[str, ...]:
        """Names proposed while typing a character: this episode's, then the other episodes' ones."""
        episode_names = self._analyzed_script.character_names if self._analyzed_script else ()
        episode_keys = {name.casefold() for name in episode_names}
        other_names = tuple(
            name
            for name, _line_count, _episode_title in self._project_knowledge.line_counts
            if name.casefold() not in episode_keys
        )
        return episode_names + other_names

    def _find_element_index(self, line_index: int) -> int:
        """Editor element of an analysis line (the same index once the text is edited)."""
        if self._is_text_edited:
            return line_index
        element_positions = list_element_source_positions(self._analyzed_script)
        return next(
            (element_index for element_index, position in enumerate(element_positions) if position[0] >= line_index),
            max(len(element_positions) - 1, 0),
        )

    def _on_script_scrolled(self, _scroll_value: int) -> None:
        """Highlight, in the scene panel, the scene at the top of the visible text."""
        self.scene_panel.highlight_scene_at(self.script_text_view.firstVisibleBlock().blockNumber())

    def set_navigator_shown(self, is_shown: bool) -> None:
        """Show or hide the navigator on the Script tab (through the ☰ button, which remembers the choice)."""
        self.navigator_button.setChecked(is_shown)

    def is_navigator_shown(self) -> bool:
        """The user's choice; the navigator itself only shows on the Script tab."""
        return self.navigator_button.isChecked()

    def show_script_tab(self) -> None:
        """Select the Script tab of the feature (the full script, where the navigator is)."""
        self.view_selector.select_view(SCRIPT_VIEW)
        self._on_view_selected(SCRIPT_VIEW)

    def showEvent(self, event: QShowEvent) -> None:
        """Follow the last show/hide choice, which may have been made in another episode."""
        self.set_navigator_shown(QSettings().value(_NAVIGATOR_VISIBLE_SETTING, True, type=bool))
        super().showEvent(event)

    def _on_navigator_toggled(self, is_shown: bool) -> None:
        """☰ button: show or hide the navigator, and remember it."""
        QSettings().setValue(_NAVIGATOR_VISIBLE_SETTING, is_shown)
        self._update_navigator_visibility()

    def _update_navigator_visibility(self) -> None:
        """The navigator and the tools row belong to the Script tab; the editor toolbar to the editor."""
        shown_page = self.view_pages.currentWidget()
        is_script_tab_shown = shown_page in (self.script_editor, self.script_text_view)
        self.script_tools_row.setVisible(is_script_tab_shown)
        self.find_bar_row.setVisible(is_script_tab_shown)
        self.editor_toolbar.setVisible(shown_page is self.script_editor)
        self.text_format_toolbar.setVisible(shown_page is self.script_editor and not self.script_editor.isReadOnly())
        self.navigator.setVisible(is_script_tab_shown and self.navigator_button.isChecked())
        if is_script_tab_shown:
            self.find_bar.set_target(shown_page)  # the find bar searches the shown script

    def _save_navigator_layout(self) -> None:
        """Remember the navigator width chosen by dragging the splitter."""
        QSettings().setValue(_SPLITTER_STATE_SETTING, self.navigator_splitter.saveState())

    def _restore_navigator_layout(self) -> None:
        """Restore the panel width and visibility of the previous session."""
        saved_splitter_state = QSettings().value(_SPLITTER_STATE_SETTING)
        if saved_splitter_state is None or not self.navigator_splitter.restoreState(saved_splitter_state):
            self.navigator_splitter.setSizes(_DEFAULT_SPLITTER_SIZES)
        with QSignalBlocker(self.navigator_button):  # the page is still being built: shown at the end
            self.navigator_button.setChecked(QSettings().value(_NAVIGATOR_VISIBLE_SETTING, True, type=bool))

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self._update_edit_hint()
        self.show_original_action.setText(self.tr("Show original"))
        self.navigator_button.setToolTip(self.tr("Show or hide the navigator: scenes and characters"))
        self.find_bar.search_field.setToolTip(self.tr("Find in the script ({0})").format(
            QKeySequence(QKeySequence.StandardKey.Find).toString(QKeySequence.SequenceFormat.NativeText)
        ))
        extensions_list = ", ".join(SUPPORTED_SCRIPT_EXTENSIONS)
        self.script_editor.setPlaceholderText(
            self.tr(
                "Type your script here: Return goes from character to dialog and back, Tab changes the line type.\n\n"
                "Or drop script files here ({0}): each one becomes an episode."
            ).format(extensions_list)
        )
        self._update_file_name_label()
        self._update_format_summary()

    def _update_format_summary(self) -> None:
        """Show the detected writing convention and the number of characters."""
        if self._analyzed_script is None:
            self.format_summary_label.setText("")
            return
        format_profile = self._analyzed_script.format_profile
        cue_style_descriptions = {
            CharacterCueStyle.NAME_LINE_WITH_COLON: self.tr("“Name :” on its own line"),
            CharacterCueStyle.CENTERED_NAME_LINE: self.tr("centered names"),
            CharacterCueStyle.UPPERCASE_NAME_LINE: self.tr("UPPERCASE names"),
            CharacterCueStyle.INLINE: self.tr("“Name{0} dialog” on one line").format(
                format_profile.inline_separator.rstrip()
            ),
            CharacterCueStyle.NATIVE: self.tr("typed elements (editor, Fountain, Final Draft)"),
            CharacterCueStyle.NONE: self.tr("no character convention found"),
        }
        self.format_summary_label.setText(
            self.tr("Format: {0} · {1} characters").format(
                cue_style_descriptions[format_profile.cue_style], len(self._analyzed_script.character_names)
            )
        )

    # ----- Background loading results ---------------------------------------

    def _on_script_loaded(self, script_path: Path, import_result: tuple[AnalyzedScript, EpisodeSource]) -> None:
        """Display the analyzed script in the editor, unless a newer file was requested meanwhile."""
        QApplication.restoreOverrideCursor()
        if script_path != self._latest_requested_script_path:
            return
        self._latest_requested_script_path = None
        analyzed_script, self._source = import_result
        self._rule_based_script = analyzed_script
        self._automatic_script = analyzed_script
        self._is_text_edited = False
        self._type_corrections, self._character_decisions = [], CharacterDecisions()
        self._structure_decisions = StructureDecisions()
        self._analyzed_script = self._build_corrected_script()
        self.undo_stack.clear()
        self._show_new_script()
        self.episode_changed.emit()
        self.start_ai_type_refinement()

    def _show_new_script(self) -> None:
        """Display a script just opened or created, in the editor."""
        self._update_file_name_label()
        self._show_read_view_text()
        self._update_format_summary()
        self._refresh_analysis_views()
        self._set_display_mode(EDIT_MODE, reload_editor=True)

    def _show_read_view_text(self) -> None:
        """The colored text of the read view (segments first: colored in the same pass as displayed)."""
        self.script_highlighter.set_classified_lines(self._analyzed_script.classified_lines)
        self.script_text_view.setPlainText(self._analyzed_script.loaded_script.text)

    def _update_file_name_label(self) -> None:
        """Where the script comes from: the imported file, or typed in the app."""
        if self._latest_requested_script_path is not None:
            return  # "Loading…" stays until the script is shown
        if self._source is None:
            self.file_name_label.setText(self.tr("Script typed in the app"))
        else:
            source_name = Path(self._source.original_path).name
            edited_suffix = self.tr(" (edited)") if self._is_text_edited else ""
            self.file_name_label.setText(self.tr("Imported from {0}").format(source_name) + edited_suffix)

    def _refresh_analysis_views(self) -> None:
        """Feed the current (corrected) analysis to the text view, panel, buttons and lists."""
        self._set_picked_lines(set())  # the lines may have moved
        self.script_text_view.set_classified_lines(self._analyzed_script.classified_lines)
        self.scene_panel.set_scenes(list_scenes(self._analyzed_script))
        self.character_panel.set_characters(self._analyzed_script.character_names)
        self.character_overview.set_analyzed_script(
            self._analyzed_script, self._character_decisions, self._project_knowledge
        )
        self._structure = build_script_structure(self._analyzed_script, self._structure_decisions)
        self.view_selector.set_counts(self._count_items_per_view(self._analyzed_script))
        if self._current_view_key not in (SCRIPT_VIEW, ScriptElementType.CHARACTER.value):
            self.occurrence_table.set_occurrences(self._list_view_occurrences(self._current_view_key))
        self._apply_character_highlight()

    def _apply_character_highlight(self) -> None:
        """Color the names of the characters selected in the navigator, in the original text and the editor."""
        if self._analyzed_script is None:
            return
        highlight_ranges = list_cue_highlight_ranges(self._analyzed_script, self.character_panel.get_highlight_colors())
        highlight_ranges += self._list_picked_line_ranges()  # after: drawn on top
        self.script_text_view.set_highlight_ranges(highlight_ranges)
        if self._is_text_edited:  # the editor's elements are the analysis lines
            self.script_editor.set_highlight_ranges(highlight_ranges)
        else:
            element_positions = list_element_source_positions(self._analyzed_script)
            self.script_editor.set_highlight_ranges(move_ranges_to_elements(highlight_ranges, element_positions))

    # ----- Characters: rename everywhere, rename or re-assign chosen cue lines -----

    def rename_character(self, old_name: str, new_name: str, other_old_names: tuple[str, ...] = ()) -> None:
        """Rename a character in this episode: its cue lines are rewritten, the character decisions follow.

        The cues of the names that are the same character are rewritten too: the names merged into it in this
        episode, and `other_old_names` (the global character's other names, from the project).
        """
        if self._analyzed_script is None:
            return
        old_names = (old_name, *list_merged_variants(self._character_decisions, old_name), *other_old_names)
        renamed_decisions = rename_in_character_decisions(self._character_decisions, old_name, new_name)
        new_text_by_element_index = {
            element_index: rename_names_in_text(script_element.text, old_names, new_name)
            for element_index, script_element in enumerate(self._list_current_elements())
            if script_element.element_type == ScriptElementType.CHARACTER
            and any(contains_name(script_element.text, name) for name in old_names)
        }
        if not new_text_by_element_index and renamed_decisions == self._character_decisions:
            return
        self._character_decisions = renamed_decisions
        self.character_panel.rename_character(old_name, new_name)
        self.character_overview.rename_character(old_name, new_name)
        if new_text_by_element_index:
            self._rewrite_elements(new_text_by_element_index)
        else:
            self._show_corrected_script()
            self.episode_changed.emit()

    def _on_speaker_edited(self, line_index: int, new_name: str) -> None:
        """A name typed in the Character cell of a list row: only that line's cue gets it."""
        cue_line_index = self._find_cue_line_of(line_index)
        if cue_line_index is not None:
            self.reassign_cue_lines([cue_line_index], new_name)

    def _merge_characters(self, merged_name: str, kept_name: str) -> None:
        """"Same character" in this episode: the merged name's cues become the kept name here at once,
        then in the other episodes and the project (through the window)."""
        self.rename_character(merged_name, kept_name)
        self.characters_merge_requested.emit(merged_name, kept_name)

    def reassign_cue_lines(self, cue_line_indexes: list[int], new_name: str) -> None:
        """Give these cue lines to `new_name` (a new or existing character); the other lines do not change."""
        cue_line_indexes = [line_index for line_index in cue_line_indexes if self._is_cue_line(line_index)]
        cue_element_indexes = self._find_cue_element_indexes(cue_line_indexes)
        current_elements = self._list_current_elements()
        self._rewrite_elements(
            {
                element_index: match_case_style(new_name, current_elements[element_index].text)
                for element_index in cue_element_indexes
            }
        )

    def get_focused_character_name(self) -> str:
        """The character the keyboard focus is on ("" if none), for the Rename character shortcut."""
        focused_widget = QApplication.focusWidget()
        if focused_widget is self.character_panel.character_list:
            return self.character_panel.get_current_character_name()
        if focused_widget is self.character_overview.characters_tree:
            return self.character_overview.get_current_character_name()
        for lines_table in (self.occurrence_table, self.character_overview.character_lines_table):
            if focused_widget is lines_table and lines_table.get_current_line_index() is not None:
                return self._get_first_speaker(lines_table.get_current_line_index())
        if focused_widget is self.script_text_view:
            return self._get_first_speaker(self.script_text_view.textCursor().blockNumber())
        if focused_widget is self.script_editor and self._analyzed_script is not None:
            return self._get_first_speaker(self._get_current_script_line())
        return ""

    def _add_character_actions_at_line(self, context_menu: QMenu, line_index: int) -> None:
        """Right-click in the script: rename the line's characters; re-assign the picked lines, else the cue lines of
        a selection over several lines, else this cue."""
        selected_cue_lines = self._list_selected_cue_lines()
        if self._picked_line_indexes:
            cue_line_indexes = sorted(self._picked_line_indexes)
        elif selected_cue_lines:
            cue_line_indexes = selected_cue_lines
        else:
            cue_line_indexes = [line_index] if self._is_cue_line(line_index) else []
        self._add_character_actions(context_menu, self._list_speakers([line_index]), cue_line_indexes)

    def _list_selected_cue_lines(self) -> list[int]:
        """The cue lines inside a text selection over several lines of the shown script ([] otherwise)."""
        shown_page = self.view_pages.currentWidget()
        if shown_page not in (self.script_editor, self.script_text_view):
            return []
        text_cursor = shown_page.textCursor()
        document = shown_page.document()
        first_block = document.findBlock(text_cursor.selectionStart())
        last_block = document.findBlock(text_cursor.selectionEnd())
        if first_block == last_block:
            return []
        if shown_page is self.script_text_view:
            selected_lines = range(first_block.blockNumber(), last_block.blockNumber() + 1)
        else:  # editor blocks are elements (empty blocks are none): back to the analysis lines
            selected_lines = {
                self._element_to_line(element_index)
                for element_index in range(self.script_editor.get_element_index_of(first_block), self.script_editor.get_element_index_of(last_block) + 1)
            }
        return sorted(line_index for line_index in selected_lines if self._is_cue_line(line_index))

    def _add_list_row_actions(self, context_menu: QMenu, line_indexes: list[int]) -> None:
        """Right-click on rows of a list tab: export the scenes (Scenes tab), the characters' actions."""
        if self._current_view_key == ScriptElementType.SCENE.value and self._analyzed_script is not None:
            scene_line_indexes = [scene.line_index for scene in list_scenes(self._analyzed_script)]
            scene_numbers = [scene_line_indexes.index(line_index) for line_index in line_indexes if line_index in scene_line_indexes]
            if scene_numbers:
                context_menu.addAction(self.tr("Export these scenes…"), lambda: self._export_scenes(scene_numbers))
        self._add_character_actions_for_rows(context_menu, line_indexes)

    def _export_scenes(self, scene_numbers: list[int]) -> None:
        self.open_export_dialog(scene_numbers=scene_numbers)

    def _export_character(self, character_name: str) -> None:
        self.open_export_dialog(character_name=character_name)

    def _add_character_actions_for_rows(self, context_menu: QMenu, line_indexes: list[int]) -> None:
        """Right-click on rows of a list (Dialog tab, a character's lines): the cue lines of their speeches."""
        cue_line_indexes = sorted(
            {cue_line_index for line_index in line_indexes if (cue_line_index := self._find_cue_line_of(line_index)) is not None}
        )
        self._add_character_actions(context_menu, self._list_speakers(line_indexes), cue_line_indexes)

    def _add_character_actions(self, context_menu: QMenu, speaker_names: list[str], cue_line_indexes: list[int]) -> None:
        add_character_rename_actions(
            context_menu,
            speaker_names,
            len(cue_line_indexes),
            self._list_proposed_character_names(),
            self.character_rename_requested.emit,
            lambda: self._ask_cue_lines_name(cue_line_indexes),
            lambda new_name: self.reassign_cue_lines(cue_line_indexes, new_name),
            self._export_character,
        )

    def _ask_cue_lines_name(self, cue_line_indexes: list[int]) -> None:
        """Re-assign to ▸ New character…: the name typed goes to these cue lines only."""
        new_name, is_accepted = QInputDialog.getText(
            self,
            self.tr("New character"),
            self.tr("Name of the new character for these {0} lines:").format(len(cue_line_indexes)),
        )
        if is_accepted and new_name.strip():
            self.reassign_cue_lines(cue_line_indexes, new_name.strip())

    def _rewrite_elements(self, new_text_by_element_index: dict[int, str]) -> None:
        """Rewrite these editor lines and analyze again, as if typed (autosaved; Cmd+Z in the editor undoes it)."""
        if not new_text_by_element_index:
            return
        if not self._is_text_edited:  # the editor shows the analysis: make sure it is the current one
            self.script_editor.set_elements(build_script_elements(self._analyzed_script))
        else:  # edited scripts are followed by line text: the renamed lines are not "changed" lines
            self._renamed_line_texts = dict(new_text_by_element_index)
        self.script_editor.replace_element_texts(new_text_by_element_index)
        self.script_editor.flush_pending_change()
        self._renamed_line_texts = {}

    def _list_current_elements(self) -> list:
        """The script elements as the editor has (or would load) them."""
        if self._is_text_edited:
            return self.script_editor.get_elements()
        return build_script_elements(self._analyzed_script)

    def _find_cue_element_indexes(self, cue_line_indexes: list[int]) -> list[int]:
        """The editor element holding the cue of each line (one per line once the text is edited)."""
        if self._is_text_edited:
            return list(cue_line_indexes)
        cue_ranges = [
            HighlightRange(line_index, cue_segment.start, cue_segment.end, "")
            for line_index in cue_line_indexes
            if (cue_segment := find_cue_segment(self._analyzed_script.classified_lines[line_index])) is not None
        ]
        element_positions = list_element_source_positions(self._analyzed_script)
        return [element_range.line_index for element_range in move_ranges_to_elements(cue_ranges, element_positions)]

    def _find_cue_line_of(self, line_index: int) -> int | None:
        """The cue line starting the speech this line belongs to (itself for a cue line), None outside speeches."""
        if self._is_cue_line(line_index):
            return line_index
        speech = find_speech_at_line(self._structure, line_index)
        return speech.first_line_index if speech is not None and self._is_cue_line(speech.first_line_index) else None

    def _is_cue_line(self, line_index: int) -> bool:
        classified_lines = self._analyzed_script.classified_lines if self._analyzed_script else ()
        return 0 <= line_index < len(classified_lines) and find_cue_segment(classified_lines[line_index]) is not None

    def _list_speakers(self, line_indexes: list[int]) -> list[str]:
        """The characters speaking these lines, each once, in order."""
        classified_lines = self._analyzed_script.classified_lines if self._analyzed_script else ()
        speaker_names = [
            speaker_name
            for line_index in line_indexes
            if 0 <= line_index < len(classified_lines)
            for speaker_name in classified_lines[line_index].speaker_names
        ]
        return list(dict.fromkeys(speaker_names))

    def _get_first_speaker(self, line_index: int) -> str:
        speaker_names = self._list_speakers([line_index])
        return speaker_names[0] if speaker_names else ""

    # ----- Picked cue lines (Shift-click in the script) -------------------------

    def _element_to_line(self, element_index: int) -> int:
        """The analysis line of an editor element (-1 for none)."""
        if element_index < 0 or self._analyzed_script is None or self._is_text_edited:
            return element_index
        element_positions = list_element_source_positions(self._analyzed_script)
        return element_positions[element_index][0] if element_index < len(element_positions) else -1

    def _on_editor_cue_pick_requested(self, element_index: int) -> None:
        self._toggle_picked_line(self._element_to_line(element_index))

    def _on_editor_line_clicked(self, element_index: int) -> None:
        self._on_line_clicked(self._element_to_line(element_index))

    def _on_line_clicked(self, line_index: int) -> None:
        """A plain click forgets the picks."""
        if self._picked_line_indexes:
            self._clear_picked_lines()

    def _toggle_picked_line(self, line_index: int) -> None:
        """Shift+Cmd-click (Shift+Ctrl-click): pick or unpick one cue line."""
        if self._is_cue_line(line_index):
            self._set_picked_lines(self._picked_line_indexes ^ {line_index})
            self._apply_character_highlight()

    def _clear_picked_lines(self) -> None:
        self._set_picked_lines(set())
        self._apply_character_highlight()

    def _set_picked_lines(self, picked_line_indexes: set[int]) -> None:
        self._picked_line_indexes = picked_line_indexes
        self.script_editor.has_picked_lines = self.script_text_view.has_picked_lines = bool(picked_line_indexes)

    def _list_picked_line_ranges(self) -> list[HighlightRange]:
        """The cue of each picked line, in the selection colors."""
        selection_color = self.palette().highlight().color().name()
        selected_text_color = self.palette().highlightedText().color().name()
        picked_ranges = []
        for line_index in sorted(self._picked_line_indexes):
            cue_segment = find_cue_segment(self._analyzed_script.classified_lines[line_index])
            if cue_segment is not None:
                picked_ranges.append(
                    HighlightRange(line_index, cue_segment.start, cue_segment.end, selection_color, selected_text_color)
                )
        return picked_ranges

    # ----- User corrections: types (right-click) and characters (Characters view) -----

    def _build_undo_actions(self) -> list:
        """Undo / Redo actions of the corrections, with the standard shortcuts."""
        self.undo_action = self.undo_stack.createUndoAction(self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = self.undo_stack.createRedoAction(self)
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        for undo_redo_action in (self.undo_action, self.redo_action):
            undo_redo_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.addAction(undo_redo_action)
        return [self.undo_action, self.redo_action]

    def _on_structure_decisions_requested(self, structure_decisions: StructureDecisions) -> None:
        """A speech relation, indication target or cue span from the right-click menu (undoable)."""
        self._push_corrections_change(
            self._type_corrections, self._character_decisions, self.tr("Change structure"), structure_decisions
        )

    def _add_structure_actions_at_line(self, context_menu: QMenu, line_index: int, position_in_line: int) -> None:
        """Right-click in the read view: the line is a line of the analysis."""
        self._add_character_actions_at_line(context_menu, line_index)
        add_structure_actions(
            context_menu,
            self._structure,
            self._structure_decisions,
            self._analyzed_script.loaded_script.lines,
            line_index,
            position_in_line,
            self._on_structure_decisions_requested,
        )

    def _add_structure_actions_at_element(self, context_menu: QMenu, element_index: int, position_in_element: int) -> None:
        """Right-click in the editor: find the analysis line of the element (one per line once edited)."""
        self.flush_pending_edits()
        if self._is_text_edited:
            self._add_structure_actions_at_line(context_menu, element_index, position_in_element)
            return
        element_positions = list_element_source_positions(self._analyzed_script)
        if element_index < len(element_positions):
            line_index, element_start = element_positions[element_index]
            self._add_structure_actions_at_line(context_menu, line_index, element_start + position_in_element)

    def _on_type_change_requested(self, line_ranges: list[LineRange], element_type: ScriptElementType) -> None:
        """Give the user's type to the chosen ranges (undoable)."""
        script_lines = self._automatic_script.loaded_script.lines
        new_corrections = [
            TypeCorrection(line_index, start, end, element_type, script_lines[line_index].text)
            for line_index, start, end in line_ranges
        ]
        self._push_corrections_change(
            self._type_corrections + new_corrections, self._character_decisions, self.tr("Change type")
        )

    def _on_type_reset_requested(self, line_ranges: list[LineRange]) -> None:
        """Give back the automatic type to the chosen ranges (undoable)."""
        remaining_corrections = self._type_corrections
        for line_index, start, end in line_ranges:
            remaining_corrections = remove_corrections_overlapping(remaining_corrections, line_index, start, end)
        self._push_corrections_change(
            remaining_corrections, self._character_decisions, self.tr("Reset to automatic type")
        )

    def _on_character_decisions_requested(self, character_decisions: CharacterDecisions) -> None:
        """A merge, split or group choice from the Characters view (undoable)."""
        self._push_corrections_change(self._type_corrections, character_decisions, self.tr("Change characters"))

    def _push_corrections_change(
        self,
        type_corrections: list[TypeCorrection],
        character_decisions: CharacterDecisions,
        command_text: str,
        structure_decisions: StructureDecisions | None = None,
    ) -> None:
        """Apply new corrections through the undo stack, so Cmd+Z can revert them."""
        corrections_before = (self._type_corrections, self._character_decisions, self._structure_decisions)
        corrections_after = (type_corrections, character_decisions, structure_decisions or self._structure_decisions)
        self.undo_stack.push(_ScriptCorrectionsCommand(self, corrections_before, corrections_after, command_text))

    def _build_corrected_script(self) -> AnalyzedScript:
        """Automatic analysis + the user's type corrections + the user's character decisions."""
        return build_corrected_script(self.get_episode())

    def set_script_corrections(
        self,
        type_corrections: list[TypeCorrection],
        character_decisions: CharacterDecisions,
        structure_decisions: StructureDecisions | None = None,
    ) -> None:
        """Apply these corrections on top of the automatic analysis and refresh (the project saves them).

        Single place where corrections change (used by the undo commands).
        """
        self._type_corrections = type_corrections
        self._character_decisions = character_decisions
        if structure_decisions is not None:
            self._structure_decisions = structure_decisions
        # Drop the selection so the user sees the new color right away.
        text_cursor = self.script_text_view.textCursor()
        text_cursor.clearSelection()
        self.script_text_view.setTextCursor(text_cursor)
        self._show_corrected_script()
        self.episode_changed.emit()

    def _show_corrected_script(self) -> None:
        """Rebuild the combined analysis and show it in every view."""
        self._analyzed_script = self._build_corrected_script()
        self.script_highlighter.set_classified_lines(self._analyzed_script.classified_lines)
        self._refresh_analysis_views()
        self._update_format_summary()

    # ----- AI second opinion on the directions ------------------------------

    def start_ai_type_refinement(self) -> None:
        """Let the AI retype the uncertain directions in the background (also Tools > Re-analyze).

        The script stays usable meanwhile; the new types appear when the AI is done.
        """
        if self._rule_based_script is None or self._is_text_edited or not is_ai_analysis_enabled():
            self.ai_status_label.setText("")  # edited text is typed by the user: no AI
            return
        if not are_ai_models_downloaded():
            self.ai_status_label.setText(
                self.tr('<a href="ai">AI analysis available: download the models…</a>')
            )
            return
        if self._ai_cancel_event is not None:
            self._ai_cancel_event.set()  # a newer analysis replaces the running one
        self._ai_cancel_event = threading.Event()
        ai_task = BackgroundTask(
            run_ai_type_refinement,
            self._rule_based_script,
            get_shared_ai_models(),
            build_user_type_examples(self._type_corrections),
            self._ai_progress_signals.progress_changed.emit,
            self._ai_cancel_event.is_set,
        )
        ai_task.signals.succeeded.connect(partial(self._on_ai_refinement_finished, self._rule_based_script))
        ai_task.signals.failed.connect(self._on_ai_refinement_failed)
        self.ai_status_label.setText(self.tr("AI: loading…"))
        ai_task.start()

    def stop_ai_type_refinement(self) -> None:
        """The user turned the AI off: stop it and go back to the rules' types."""
        if self._ai_cancel_event is not None:
            self._ai_cancel_event.set()
            self._ai_cancel_event = None
        self.ai_status_label.setText("")
        if self._rule_based_script is not None and self._automatic_script is not self._rule_based_script:
            self._automatic_script = self._rule_based_script
            self._show_corrected_script()
            self.episode_changed.emit()

    def _on_ai_progress(self, reviewed_count: int, total_count: int) -> None:
        self.ai_status_label.setText(self.tr("AI: {0}/{1} directions…").format(reviewed_count, total_count))

    def _on_ai_refinement_finished(self, source_script: AnalyzedScript, refined_script: AnalyzedScript) -> None:
        """Show the AI's types, unless another script was opened (or the AI turned off) meanwhile."""
        if source_script is not self._rule_based_script or self._ai_cancel_event is None:
            return
        self._ai_cancel_event = None
        self._automatic_script = refined_script
        self._show_corrected_script()
        self.episode_changed.emit()
        if self._display_mode != ORIGINAL_MODE and not self._is_text_edited:
            self.script_editor.set_elements(build_script_elements(self._analyzed_script))  # nothing typed yet
            self._apply_character_highlight()
        self.ai_status_label.setText(
            self.tr("AI: {0} directions retyped").format(count_ai_typed_segments(refined_script))
        )
        self.ai_status_label.setToolTip(
            self.tr("Dashed underline: type chosen by the AI. Right-click the text to change it.")
        )

    def _on_ai_refinement_failed(self, error_message: str) -> None:
        self._ai_cancel_event = None
        self.ai_status_label.setText(self.tr("AI analysis failed"))
        self.ai_status_label.setToolTip(error_message)

    # ----- Editor: edit mode, layout, export ---------------------------------

    def open_export_dialog(self, scene_numbers: list[int] | None = None, character_name: str = "") -> bool:
        """File ▸ Export…: the whole script, some scenes or a character's lines, as Fountain or PDF (True if written)."""
        self.flush_pending_edits()
        if self._analyzed_script is None:
            return False
        script_elements = self._list_current_elements()
        export_dialog = ScriptExportDialog(list_scene_titles(script_elements), self._analyzed_script.character_names, self)
        if scene_numbers:
            export_dialog.preselect_scenes(scene_numbers)
        if character_name:
            export_dialog.preselect_character(character_name)
        if not export_dialog.exec():
            return False
        return self._export(export_dialog.get_choice(), script_elements)

    def _export(self, export_choice: ExportChoice, script_elements: list) -> bool:
        if export_choice.kind == WHOLE_SCRIPT and export_choice.file_format == FOUNTAIN_FORMAT:
            return self.export_fountain()  # remembered as the episode's export
        if export_choice.kind == SCENES:
            script_elements = select_scene_elements(script_elements, export_choice.scene_numbers)
        elif export_choice.kind == CHARACTER:
            speakers_by_element = [
                tuple(self._list_speakers([self._element_to_line(element_index)])) for element_index in range(len(script_elements))
            ]
            script_elements = select_character_elements(
                script_elements, speakers_by_element, export_choice.character_name, export_choice.character_mode
            )
        export_path = self._ask_export_path(export_choice)
        if export_path is None:
            return False
        try:
            self._write_export_file(export_path, script_elements, export_choice.file_format)
        except OSError as error:
            QMessageBox.warning(self, self.tr("Cannot export script"), self.tr("{0} could not be written:\n{1}").format(export_path.name, error))
            return False
        QSettings().setValue(_LAST_SCRIPT_FOLDER_SETTING, str(export_path.parent))
        return True

    def _write_export_file(self, export_path: Path, script_elements: list, file_format: str) -> None:
        """Fountain, or a PDF laid out and formatted like the editor. Raises OSError when it cannot be written."""
        if file_format == FOUNTAIN_FORMAT:
            save_fountain_file(export_path, script_elements)
            return
        name_formats, cue_formats = self.script_formatting.get_drawn_name_formats()
        save_pdf_file(
            export_path, script_elements, self.script_editor.get_page_layout(), self.editor_toolbar.get_script_font(), name_formats, cue_formats
        )

    def _ask_export_path(self, export_choice: ExportChoice) -> Path | None:
        """The file to write; the proposed name says what is in it ("Episode 1 - Joe.pdf")."""
        extension = _FOUNTAIN_EXTENSION if export_choice.file_format == FOUNTAIN_FORMAT else _PDF_EXTENSION
        name_parts = [self._title or self.tr("Untitled")]
        if export_choice.kind == CHARACTER:
            name_parts.append(export_choice.character_name)
        elif export_choice.kind == SCENES:
            name_parts.append(self.tr("scenes"))
        last_folder = Path(QSettings().value(_LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        file_filter = self.tr("Fountain scripts (*.fountain)") if extension == _FOUNTAIN_EXTENSION else self.tr("PDF files (*.pdf)")
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self, self.tr("Export"), str(last_folder / (" - ".join(name_parts) + extension)), file_filter
        )
        if not chosen_path:
            return None
        export_path = Path(chosen_path)
        return export_path if export_path.suffix.lower() == extension else export_path.with_suffix(extension)

    def export_fountain(self) -> bool:
        """File > Export script as Fountain…: choose a .fountain file (the imported file is never overwritten)."""
        self.flush_pending_edits()
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self, self.tr("Export script"), str(self._get_default_export_path()), self.tr("Fountain scripts (*.fountain)")
        )
        if not chosen_path:
            return False
        script_path = Path(chosen_path)
        if script_path.suffix.lower() != _FOUNTAIN_EXTENSION:
            script_path = script_path.with_suffix(_FOUNTAIN_EXTENSION)
        return self._write_fountain_file(script_path)

    def _on_page_layout_changed(self, page_layout: ScriptPageLayout) -> None:
        """Another layout chosen in the list: the episode's changes to the previous one are given up (asked first)."""
        if self.script_formatting.formatting.is_layout_modified and page_layout.key != self._shown_layout_key:
            if not self._confirm_giving_up_layout_changes():
                self.editor_toolbar.select_page_layout(self._shown_layout_key)
                return
            self.script_formatting.reset_type_formats()
        self._apply_page_layout()
        self.episode_changed.emit()

    def _confirm_giving_up_layout_changes(self) -> bool:
        answer = QMessageBox.question(
            self,
            self.tr("Change the layout?"),
            self.tr("The changes made to the layout in this episode will be lost. Save them first with "
                    "“Save the changes as a custom layout…” in the layout list."),
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard

    def _apply_page_layout(self) -> None:
        """The chosen layout, with the episode's changes to it, in the editor."""
        chosen_layout = self.editor_toolbar.get_page_layout()
        self._shown_layout_key = chosen_layout.key
        self.script_editor.set_page_layout(with_type_formats(chosen_layout, self.script_formatting.formatting.type_formats))
        self.script_formatting.set_layout(chosen_layout)
        self.editor_toolbar.set_layout_modified(self.script_formatting.formatting.is_layout_modified)
        self._show_format_at_cursor()

    # ----- The user's formatting (letters, characters, setups, line types) ------

    def _build_formatting(self) -> None:
        """The formatting toolbar, and where its formats go (`ScriptFormatting`)."""
        self.text_format_toolbar = TextFormatToolbar()
        self.script_formatting = ScriptFormatting(self.script_editor, self._list_speakers_of_element, self)
        self.script_formatting.formatting_changed.connect(self._on_formatting_changed)
        self.text_format_toolbar.text_format_chosen.connect(self._on_text_format_chosen)
        self.text_format_toolbar.clear_requested.connect(self._on_clear_format_requested)
        self.script_editor.text_format_requested.connect(self._on_text_format_chosen)
        self.script_editor.cursorPositionChanged.connect(self._show_format_at_cursor)

    def _on_text_format_chosen(self, text_format: TextFormat) -> None:
        self.script_formatting.apply_text_format(text_format)
        self._show_format_at_cursor()

    def _on_clear_format_requested(self) -> None:
        self.script_editor.clear_user_format()
        self._show_format_at_cursor()

    def _show_format_at_cursor(self) -> None:
        """The toolbar shows the letters' format; the display font where no font or size was chosen."""
        self.text_format_toolbar.show_format(
            self.script_editor.get_shown_format_at_cursor(), self.editor_toolbar.get_script_font()
        )

    def _on_formatting_changed(self) -> None:
        """A rule changed (a character, a setup, a line type): draw it and save the episode."""
        self._apply_page_layout()
        self.episode_changed.emit()

    def _list_speakers_of_element(self, element_index: int) -> list[str]:
        return self._list_speakers([self._element_to_line(element_index)])

    def _on_layout_save_requested(self, is_new: bool) -> None:
        """Save layout / Save as a new layout…: the questions, then the popup (from the window) on the result.

        A built-in layout cannot change: its save makes a new layout. The episode changes only once the popup
        saves the layout (`show_page_layout`); a cancelled popup changes nothing.
        """
        self.flush_pending_edits()
        base_layout = self.editor_toolbar.get_page_layout()
        layout_save_plan = plan_layout_save(self, base_layout, self.script_editor.get_elements(), self.script_formatting.formatting)
        if layout_save_plan is None:
            return
        self._pending_layout_save = layout_save_plan
        is_new = is_new or not base_layout.key.startswith(CUSTOM_LAYOUT_KEY_PREFIX)
        self.layout_editing_requested.emit(layout_save_plan.page_layout, is_new)

    def _on_layout_editing_requested(self, page_layout: ScriptPageLayout, is_new: bool) -> None:
        """New layout… / Edit this layout…: not a save of the episode's formatting."""
        self._pending_layout_save = None
        self.layout_editing_requested.emit(page_layout, is_new)

    def _finish_layout_save(self) -> None:
        """The layout has the episode's formatting now: the episode's own rules and redundant line formats go."""
        format_runs_by_element_index = self._pending_layout_save.format_runs_by_element_index
        self._pending_layout_save = None
        self.script_formatting.clear_formatting()
        if format_runs_by_element_index:
            self.script_editor.set_element_format_runs(format_runs_by_element_index)
            self.flush_pending_edits()

    def _on_layout_changes_reset_requested(self) -> None:
        self.script_formatting.reset_type_formats()

    def _on_edit_requested(self, line_index: int) -> None:
        """A click in the original text: edit the script, the cursor on the clicked line."""
        self._set_display_mode(EDIT_MODE, reload_editor=self._is_editor_reload_needed())
        self.script_editor.go_to_element(self._find_element_index(line_index))

    def _on_editor_edit_requested(self) -> None:
        """A click in the read view: edit there (the editor already holds the text and the cursor)."""
        self._set_display_mode(EDIT_MODE, reload_editor=False)

    def _on_read_requested(self) -> None:
        """Esc in the editor or the original text: the read view."""
        self._set_display_mode(READ_MODE, reload_editor=self._display_mode == ORIGINAL_MODE and self._is_editor_reload_needed())

    def _on_show_original_triggered(self, is_checked: bool) -> None:
        """Right-click ▸ Show original: the original text (where types are corrected), or back to the read view."""
        if is_checked:
            self._set_display_mode(ORIGINAL_MODE, reload_editor=False)
        else:
            self._set_display_mode(READ_MODE, reload_editor=self._is_editor_reload_needed())

    def _is_editor_reload_needed(self) -> bool:
        """Back from the original text: the editor shows the analysis again, unless the user's typing is newer."""
        return not self._is_text_edited or bool(self._type_corrections)

    def _update_edit_hint(self) -> None:
        """How to switch mode, now that no button does it."""
        if self._display_mode == EDIT_MODE:
            self.edit_hint_label.setText(self.tr("Esc: read view"))
        else:
            self.edit_hint_label.setText(self.tr("Click the script to edit it"))

    def _set_display_mode(self, display_mode: str, reload_editor: bool) -> None:
        """Show the editor (filled from the current analysis if asked), its read view, or the original text."""
        self._display_mode = display_mode
        is_original_shown = display_mode == ORIGINAL_MODE
        self._update_edit_hint()
        if not is_original_shown and reload_editor and self._analyzed_script is not None:
            self.script_editor.set_elements(build_script_elements(self._analyzed_script))
            self._apply_character_highlight()
        self.script_editor.set_character_names(self._list_proposed_character_names())
        if is_original_shown and self._is_text_edited:
            self._show_read_view_text()
            self._apply_character_highlight()  # the new text lost the extra selections
        self.script_editor.set_read_only_view(display_mode == READ_MODE)
        self._update_navigator_visibility()  # the formatting toolbar is for editing only
        self.editor_toolbar.set_type_choice_shown(display_mode == EDIT_MODE)
        self.show_original_action.setChecked(is_original_shown)
        self._current_view_key = SCRIPT_VIEW
        self.view_selector.select_view(SCRIPT_VIEW)
        shown_view = self.script_text_view if is_original_shown else self.script_editor
        self.view_pages.setCurrentWidget(shown_view)
        shown_view.setFocus()

    def _on_view_page_changed(self, _page_index: int) -> None:
        """The navigator and the tools row show with the Script tab only, the editor toolbar with the editor."""
        self._update_navigator_visibility()

    def _on_editor_elements_changed(self) -> None:
        """The user typed: rebuild the analysis from the editor (types known, nothing guessed)."""
        if not self._is_text_edited and self._ai_cancel_event is not None:
            self._ai_cancel_event.set()  # the AI result would be for the old text
            self._ai_cancel_event = None
            self.ai_status_label.setText("")
        script_elements = self.script_editor.get_elements()
        edited_script = analyze_script_elements(script_elements, self._get_analysis_path())
        self._structure_decisions = self._follow_structure_decisions(edited_script)
        # A merged name whose cues are gone is free again (typed later, it is a new character).
        self._character_decisions = without_unused_merges(self._character_decisions, edited_script.character_names)
        self._is_text_edited = True
        self._type_corrections = []  # they are in the edited text now
        self.undo_stack.clear()
        self._rule_based_script = self._automatic_script = edited_script
        self._show_corrected_script()
        self.script_editor.set_character_names(self._list_proposed_character_names())
        self._update_file_name_label()
        self.episode_changed.emit()

    def _follow_structure_decisions(self, edited_script: AnalyzedScript) -> StructureDecisions:
        """Keep the structure decisions on the same text after an edit (lines moved or split into elements)."""
        new_lines = edited_script.loaded_script.lines
        if self._is_text_edited:
            old_lines = tuple(
                replace(line, text=self._renamed_line_texts[line_index]) if line_index in self._renamed_line_texts else line
                for line_index, line in enumerate(self._rule_based_script.loaded_script.lines)
            )
            followed_decisions = reanchor_structure_decisions(self._structure_decisions, old_lines, new_lines)
            return with_current_line_texts(followed_decisions, new_lines) if self._renamed_line_texts else followed_decisions
        element_positions = list_element_source_positions(self._analyzed_script)
        return remap_structure_decisions(self._structure_decisions, element_positions, new_lines)

    def _write_fountain_file(self, script_path: Path) -> bool:
        """Save the script (edited or not) as Fountain; tell the user if it fails."""
        script_elements = (
            self.script_editor.get_elements() if self._is_text_edited else build_script_elements(self._analyzed_script)
        )
        try:
            save_fountain_file(script_path, script_elements)
        except OSError as error:
            QMessageBox.warning(self, self.tr("Cannot export script"), self.tr("{0} could not be written:\n{1}").format(script_path.name, error))
            return False
        self._export_path = str(script_path)
        QSettings().setValue(_LAST_SCRIPT_FOLDER_SETTING, str(script_path.parent))
        self.episode_changed.emit()
        return True

    def _get_analysis_path(self) -> Path:
        """Path given to the analysis of edited text: the imported file, or the episode title."""
        if self._source is not None:
            return Path(self._source.original_path)
        return Path((self._title or self.tr("Untitled")) + _FOUNTAIN_EXTENSION)

    def _get_default_export_path(self) -> Path:
        """Proposed file: the last export, else the episode title as .fountain in the last folder."""
        if self._export_path:
            return Path(self._export_path)
        last_folder = Path(QSettings().value(_LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        return last_folder / ((self._title or self.tr("Untitled")) + _FOUNTAIN_EXTENSION)

    def _on_script_load_failed(self, script_path: Path, error_message: str) -> None:
        """Tell the user why the file could not be read and restore the previous state."""
        QApplication.restoreOverrideCursor()
        if script_path != self._latest_requested_script_path:
            return
        self._latest_requested_script_path = None
        self._update_file_name_label()
        QMessageBox.warning(
            self,
            self.tr("Cannot open script"),
            self.tr("{0} could not be read:\n{1}").format(script_path.name, error_message),
        )

    # ----- Drag and drop ----------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Accept the drag only for local files that are all in a supported format."""
        if not _get_dropped_script_paths(event):
            event.ignore()
            return
        self.setStyleSheet(_DROP_HIGHLIGHT_STYLE)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QEvent) -> None:
        self.setStyleSheet("")
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setStyleSheet("")
        dropped_script_paths = _get_dropped_script_paths(event)
        if not dropped_script_paths:
            return
        event.acceptProposedAction()
        self.script_files_chosen.emit(dropped_script_paths)


# (type corrections, character decisions, structure decisions): what the user changed on top of the analysis.
_ScriptCorrections = tuple[list[TypeCorrection], CharacterDecisions, StructureDecisions]


class _ScriptCorrectionsCommand(QUndoCommand):
    """Undoable change of the user's corrections (before -> after)."""

    def __init__(
        self,
        script_tab: ScriptTab,
        corrections_before: _ScriptCorrections,
        corrections_after: _ScriptCorrections,
        command_text: str,
    ) -> None:
        super().__init__(command_text)
        self._script_tab = script_tab
        self._corrections_before = (list(corrections_before[0]), *corrections_before[1:])
        self._corrections_after = (list(corrections_after[0]), *corrections_after[1:])

    def redo(self) -> None:
        self._script_tab.set_script_corrections(*self._corrections_after)

    def undo(self) -> None:
        self._script_tab.set_script_corrections(*self._corrections_before)


def _get_dropped_script_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The dragged script files, or [] if any dragged item is not a local script file."""
    dragged_urls = event.mimeData().urls()
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dragged_paths = [Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls]
    if not all(is_supported_script_file(dragged_path) for dragged_path in dragged_paths):
        return []
    return dragged_paths


def _import_script_file(script_path: Path) -> tuple[AnalyzedScript, EpisodeSource]:
    """Analyze a script file and describe where it comes from (run in the background)."""
    return analyze_script(script_path), build_episode_source(script_path)


def _scroll_cursor_to_top_third(text_widget: QTextEdit | QPlainTextEdit) -> None:
    """Scroll so the cursor line sits a third of the way down the view (as far as the scrollbar allows).

    A QTextEdit scrolls in pixels, a QPlainTextEdit in lines: a few passes absorb wrapped lines.
    """
    scroll_bar = text_widget.verticalScrollBar()
    target_top = text_widget.viewport().height() // 3
    for _pass in range(_TOP_THIRD_SCROLL_PASSES):
        pixel_offset = text_widget.cursorRect().top() - target_top
        if isinstance(text_widget, QPlainTextEdit):
            scroll_step = round(pixel_offset / text_widget.fontMetrics().lineSpacing())
        else:
            scroll_step = pixel_offset
        previous_value = scroll_bar.value()
        scroll_bar.setValue(previous_value + scroll_step)
        if scroll_bar.value() == previous_value:
            return
