"""One episode of the project: its script in the editor (the default) or colored by type, its lists and characters.

The tab assembles the widgets (`script_tab_widgets.py`) and the collaborators that do the work, and wires them.
The analysis state of the episode is `state` (`core/project/episode_state.py`); `get_episode()` gives what the
project saves. Scripts dropped or chosen are passed on (`script_files_chosen`): the episode tabs decide which
episode receives them.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QShowEvent

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.character_highlight import list_cue_highlight_ranges
from easy_saga.core.episode.script.character_suggestions import ProjectNameKnowledge
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, build_script_elements
from easy_saga.core.episode.script.proposed_names import (
    has_same_character_knowledge,
    list_proposed_character_names,
)
from easy_saga.core.episode.script.script_overview import list_scenes
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.core.project.episode_state import EpisodeScriptState
from easy_saga.core.project.project_model import Episode, EpisodeSource, build_empty_episode
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.episode.script.ai_refinement_controller import AiRefinementController
from easy_saga.ui.episode.script.character_actions import CharacterActions
from easy_saga.ui.episode.script.character_renaming import CharacterRenaming
from easy_saga.ui.episode.script.script_context_menus import ScriptContextMenus
from easy_saga.ui.episode.script.script_corrections import ScriptCorrections
from easy_saga.ui.episode.script.script_info import describe_script_format, describe_script_source
from easy_saga.ui.episode.script.script_docking import ScriptDocking
from easy_saga.ui.episode.script.script_export_actions import ScriptExportActions
from easy_saga.ui.episode.script.script_layout_controller import ScriptLayoutController
from easy_saga.ui.episode.script.script_loading import ScriptLoading
from easy_saga.ui.episode.script.script_navigator_layout import ScriptNavigatorLayout
from easy_saga.ui.episode.script.script_picks import ScriptPicks
from easy_saga.ui.episode.script.script_spelling import ScriptSpelling
from easy_saga.ui.episode.script.script_tab_widgets import (
    build_script_tab_widgets,
    retranslate_script_tab_widgets,
)
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW, count_items_per_view
from easy_saga.ui.episode.script.script_views import EDIT_MODE, ORIGINAL_MODE, ScriptViews


class ScriptTab(DockableArea):
    """One episode: the script editor (default), its read view or the original text, the type lists and characters."""

    ai_analysis_requested = Signal()  # the user clicked the "download the AI models" link
    speech_settings_requested = Signal()  # Livetyping's link to Tools ▸ Rush analysis… (the speech model)
    episode_changed = Signal()  # something saved in the project changed (text, analysis, decisions, layout)
    script_files_chosen = Signal(list)  # list[Path]: script files dropped or chosen with the button
    layout_editing_requested = Signal(object, bool)  # (layout, is_new), from the layout list
    character_color_chosen = Signal(str, str)  # character name, own highlight color ("" for the selection colors)
    highlight_settings_requested = Signal()  # the navigator's right-click ▸ Highlight colors…
    character_rename_requested = Signal(str)  # "Rename…" on a character: rename it everywhere (asked by the window)
    character_rename_typed = Signal(str, str)  # old name, new name typed in place: rename everywhere
    characters_merge_requested = Signal(str, str)  # merged name, kept name: the other episodes and the project follow

    def __init__(self, episode: Episode | None = None, selection: EpisodeSelection | None = None) -> None:
        super().__init__("script", has_title_bar=False)
        self.setObjectName("ScriptTab")
        # Needed for the stylesheet border to be painted on a plain QWidget.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        episode = episode or build_empty_episode(self.tr("Untitled"))
        self.state = EpisodeScriptState(episode)  # the analysis, the user's corrections and decisions
        # What the other episodes of the project know about the names (for the name suggestions).
        self.project_knowledge = ProjectNameKnowledge()
        build_script_tab_widgets(self, selection or EpisodeSelection(self))
        self._build_collaborators()
        self._connect_texts()
        self._connect_tools()
        self._connect_lists()
        self.views.update_tools_visibility()
        self._update_colors()
        self.load_episode(episode)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._update_colors)

    # ----- Public API -------------------------------------------------------

    def load_episode(self, episode: Episode) -> None:
        """Show a saved episode as it was: nothing is analyzed again."""
        self.loading.forget_loading()  # a script still loading is not shown
        self.state.load(episode)
        self.export_actions.export_path = episode.export_path
        self.corrections.undo_stack.clear()
        self.layout_controller.load(episode.page_layout_key, episode.formatting)
        self._show_new_script()

    def get_episode(self) -> Episode:
        """Everything the project saves about this episode, as it is now."""
        return self.state.to_episode(
            self.editor_toolbar.get_page_layout().key,
            self.export_actions.export_path,
            self.script_formatting.formatting,
        )

    def get_title(self) -> str:
        """The episode's title."""
        return self.state.title

    def get_source_format(self) -> str:
        """The imported file's extension ("" for a script typed in the app)."""
        return self.state.source.file_format if self.state.source else ""

    def set_title(self, title: str) -> None:
        """Rename the episode (shown on its tab)."""
        if title and title != self.state.title:
            self.state.title = title
            self.episode_changed.emit()

    def is_empty(self) -> bool:
        """True for an episode with no script yet (an imported script can go there)."""
        if self.views.display_mode != ORIGINAL_MODE:
            has_no_text = not self.script_editor.get_elements()
        else:
            has_no_text = not self.state.corrected_script.classified_lines
        return self.state.source is None and not self.loading.is_loading() and has_no_text

    def set_custom_layouts(self, custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own layouts of the project, offered in the layout list."""
        self.layout_controller.set_custom_layouts(custom_layouts)

    def show_page_layout(self, layout_key: str) -> None:
        """Use this layout for the episode (e.g. one the user just created, maybe from the episode's formatting)."""
        self.layout_controller.show_page_layout(layout_key)

    def set_project_name_knowledge(self, project_knowledge: ProjectNameKnowledge) -> None:
        """What the other episodes know: their names and merges feed this episode's suggestions."""
        if project_knowledge == self.project_knowledge:
            return  # nothing new: the review is not rebuilt
        if not has_same_character_knowledge(project_knowledge, self.project_knowledge):  # not for new places alone
            self.character_overview.set_analyzed_script(
                self.state.corrected_script, self.state.character_decisions, project_knowledge
            )
        self.project_knowledge = project_knowledge
        self.views.refresh_proposed_names()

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

    def show_character(self, character_name: str) -> None:
        """Show the Characters view with this character selected (from the project's Characters tab)."""
        self.views.show_character(character_name)

    def show_view(self, view_key: str) -> None:
        """Show the full script or one list (VIEW_KEYS), as its view button does (e.g. from the project tree)."""
        self.views.select_view(view_key)

    def show_script_tab(self) -> None:
        """Select the Script tab of the feature (the full script, where the navigator is)."""
        self.views.select_view(SCRIPT_VIEW)

    def go_to_line(self, line_index: int) -> None:
        """Show this line of the analysis (in the editor or the read view), e.g. from the Characters tab."""
        self.views.go_to_script_line(line_index)

    def set_navigator_shown(self, is_shown: bool) -> None:
        """Show or hide the navigator."""
        self.navigator_layout.set_shown(is_shown)

    def is_navigator_shown(self) -> bool:
        """True when the navigator is shown."""
        return self.navigator_layout.is_shown()

    def list_scenes(self) -> list[tuple[str, int]]:
        """(title, line index) of each scene of the script, in order (for the project tree)."""
        return [(scene.title, scene.line_index) for scene in list_scenes(self.state.corrected_script)]

    def flush_pending_edits(self) -> None:
        """Take into account what was typed in the last 0.5 s (before saving)."""
        self.script_editor.flush_pending_change()

    def rename_character(self, old_name: str, new_name: str, other_old_names: tuple[str, ...] = ()) -> None:
        """Rename a character in this episode (asked by the window, for every episode)."""
        self.renaming.rename_character(old_name, new_name, other_old_names)

    def reassign_cue_lines(self, cue_line_indexes: list[int], new_name: str) -> None:
        """Give those cue lines to another character."""
        self.renaming.reassign_cue_lines(cue_line_indexes, new_name)

    def get_focused_character_name(self) -> str:
        """The character the user acts on (chosen or under the cursor)."""
        return self.renaming.get_focused_character_name()

    def start_ai_type_refinement(self) -> None:
        """Let the AI retype the uncertain directions in the background (also Tools > Re-analyze).

        The script stays usable meanwhile; the new types appear when the AI is done.
        Edited text is typed by the user: no AI.
        """
        self.ai_refinement.start()

    def stop_ai_type_refinement(self) -> None:
        """The user turned the AI off: stop it and go back to the rules' types."""
        if self.ai_refinement.stop():
            self._show_corrected_script()
            self.episode_changed.emit()

    # ----- What the collaborators read -----------------------------------------

    def list_current_elements(self) -> list[ScriptElement]:
        """The script elements as the editor has (or would load) them."""
        if self.state.is_text_edited:
            return self.script_editor.get_elements()
        return build_script_elements(self.state.corrected_script)

    def list_speakers_of_element(self, element_index: int) -> list[str]:
        """The speakers of an editor's element."""
        return self.state.get_line_lookup().list_speakers_of_element(element_index)

    def get_character_names(self) -> tuple[str, ...]:
        """The script's character names."""
        return self.state.corrected_script.character_names

    def get_pdf_look(self) -> tuple[ScriptPageLayout, QFont, dict[str, TextFormat], dict[str, TextFormat]]:
        """The page layout, font and formats of the PDF."""
        return self.layout_controller.get_pdf_look()

    def list_proposed_character_names(self) -> tuple[str, ...]:
        """The names proposed for a character: the script's and the project's."""
        return list_proposed_character_names(self.state.corrected_script, self.project_knowledge)

    def apply_character_highlight(self) -> None:
        """Color the names of the characters selected in the navigator, and the picked cues, in both texts."""
        highlight_ranges = list_cue_highlight_ranges(
            self.state.corrected_script, self.character_panel.get_highlight_colors()
        )
        highlight_ranges += self.picks.list_highlight_ranges(self.palette())  # after: drawn on top
        self.script_text_view.set_highlight_ranges(highlight_ranges)
        self.script_editor.set_highlight_ranges(self.state.get_line_lookup().move_ranges_to_elements(highlight_ranges))

    def show_read_view_text(self) -> None:
        """The colored text of the original text view (segments first: colored in the same pass as displayed)."""
        self.script_highlighter.set_classified_lines(self.state.corrected_script.classified_lines)
        self.script_text_view.setPlainText(self.state.corrected_script.loaded_script.text)

    # ----- Assembling ------------------------------------------------------------

    def _build_collaborators(self) -> None:
        get_line_lookup = self.state.get_line_lookup
        script_views = (self.script_editor, self.script_text_view)
        self.views = ScriptViews(self)
        self.docking_of_pages = ScriptDocking(self)
        self.navigator_layout = ScriptNavigatorLayout(self.navigator_button, self.navigator_splitter)
        self.corrections = ScriptCorrections(self, self.state)
        self.export_actions = ScriptExportActions(self, self)
        self.loading = ScriptLoading(self, self.file_name_label)
        self.loading.watch_drops_on(self.script_editor.viewport(), self.script_text_view.viewport())
        self.ai_refinement = AiRefinementController(self.ai_status_label, self.state)
        self.picks = ScriptPicks(self, get_line_lookup, script_views)
        self.character_actions = CharacterActions(
            self,
            get_line_lookup,
            self.picks,
            script_views,
            self.view_pages.currentWidget,
            self.list_proposed_character_names,
        )
        self.renaming = CharacterRenaming(self)
        self.spelling = ScriptSpelling(self.script_editor, self.list_proposed_character_names)
        self.context_menus = ScriptContextMenus(self)
        self.layout_controller = ScriptLayoutController(
            self, self.script_editor, self.editor_toolbar, self.format_tools, self.list_speakers_of_element
        )
        self.script_formatting = self.layout_controller.script_formatting

    def _connect_texts(self) -> None:
        """The editor, the original text, and what their right-click and clicks ask."""
        views, picks = self.views, self.picks
        self.script_text_view.type_change_requested.connect(self.corrections.change_types)
        self.script_text_view.type_reset_requested.connect(self.corrections.reset_types)
        self.script_text_view.edit_requested.connect(views.on_edit_requested)
        self.script_text_view.read_requested.connect(views.on_read_requested)
        self.script_text_view.add_context_menu_actions(
            [self.show_original_action, *self.corrections.build_undo_actions()]
        )
        self.script_text_view.set_context_menu_extender(self.context_menus.add_actions_at_line)
        self.script_text_view.cue_pick_requested.connect(picks.toggle)
        self.script_text_view.line_clicked.connect(lambda _line_index: picks.clear())
        self.script_text_view.picks_clear_requested.connect(picks.clear)
        self.script_text_view.verticalScrollBar().valueChanged.connect(
            lambda _value: self.scene_panel.highlight_scene_at(self.script_text_view.firstVisibleBlock().blockNumber())
        )
        self.show_original_action.triggered.connect(views.on_show_original_triggered)
        self.script_editor.set_context_menu_extender(self.context_menus.add_actions_at_element)
        self.script_editor.current_type_changed.connect(self.editor_toolbar.show_current_type)
        self.script_editor.elements_changed.connect(self._on_editor_elements_changed)
        self.script_editor.cue_pick_requested.connect(
            lambda element_index: picks.toggle(self.state.get_line_lookup().element_to_line(element_index))
        )
        self.script_editor.line_clicked.connect(lambda _element_index: picks.clear())
        self.script_editor.picks_clear_requested.connect(picks.clear)
        self.script_editor.read_requested.connect(views.on_read_requested)
        self.script_editor.edit_requested.connect(views.on_editor_edit_requested)
        picks.picks_changed.connect(self.apply_character_highlight)

    def _connect_tools(self) -> None:
        """The view buttons, the toolbars, Cmd+F, the navigator, and the collaborators' results."""
        self.view_selector.view_selected.connect(self.views.select_view)
        self.view_pages.currentChanged.connect(lambda _page_index: self.views.update_tools_visibility())
        self.find_action.triggered.connect(self.views.focus_search)
        self.find_button.clicked.connect(self.views.focus_search)
        self.editor_toolbar.element_type_chosen.connect(self.script_editor.set_current_type)
        self.editor_toolbar.script_font_changed.connect(self.script_editor.set_script_font)
        self.navigator_layout.visibility_changed.connect(self.views.update_tools_visibility)
        self.layout_controller.changed.connect(self.episode_changed.emit)
        self.layout_controller.layout_editing_requested.connect(self.layout_editing_requested)
        self.corrections.corrections_applied.connect(self._on_corrections_applied)
        self.export_actions.export_path_changed.connect(self.episode_changed.emit)
        self.loading.script_imported.connect(self._on_script_imported)
        self.loading.load_failed.connect(self._update_file_name_label)
        self.loading.script_files_chosen.connect(self.script_files_chosen)
        self.ai_status_label.linkActivated.connect(lambda _link: self.ai_analysis_requested.emit())
        self.live_typing.speech_settings_requested.connect(self.speech_settings_requested)
        self.ai_refinement.script_refined.connect(self._on_ai_script_refined)
        self.character_actions.rename_requested.connect(self.character_rename_requested)
        self.character_actions.merge_requested.connect(self.character_rename_typed)  # renamed to the kept name
        self.character_actions.reassign_requested.connect(self.renaming.reassign_cue_lines)
        self.character_actions.export_requested.connect(self.export_actions.export_character)
        self.renaming.characters_merged.connect(self.characters_merge_requested)
        self.renaming.renamed_without_text_change.connect(self._on_corrections_applied)

    def _connect_lists(self) -> None:
        """The navigator panels, the Characters view and the list tabs."""
        self.character_panel.hide_requested.connect(lambda: self.navigator_layout.set_shown(False))
        self.scene_panel.scene_activated.connect(self.views.go_to_script_line)
        self.scene_panel.scenes_export_requested.connect(self.export_actions.export_scenes)
        self.character_panel.highlight_changed.connect(self.apply_character_highlight)
        self.character_panel.character_color_chosen.connect(self.character_color_chosen)
        self.character_panel.highlight_settings_requested.connect(self.highlight_settings_requested)
        self.character_panel.character_clicked.connect(self.views.go_to_next_line_of_character)
        for character_widget in (self.character_panel, self.character_overview):
            character_widget.character_rename_requested.connect(self.character_rename_requested)
            character_widget.character_export_requested.connect(self.export_actions.export_character)
            character_widget.character_rename_typed.connect(self.character_rename_typed)  # merged: renamed to it
        self.character_overview.line_activated.connect(self.views.go_to_script_line)
        self.character_overview.character_decisions_requested.connect(self.corrections.change_character_decisions)
        self.character_overview.characters_merge_requested.connect(self.renaming.merge_characters)
        self.character_overview.lines_reassign_requested.connect(self.character_actions.reassign_rows)
        self.character_overview.character_lines_table.set_lines_menu_extender(
            self.character_actions.add_actions_for_rows
        )
        for lines_table in (self.character_overview.character_lines_table, self.occurrence_table):
            lines_table.set_character_choices(
                self.character_actions.list_proposed_names, self.character_actions.reassign_rows_or_ask
            )
        self.occurrence_table.line_activated.connect(self.views.go_to_script_line)
        self.occurrence_table.set_lines_menu_extender(self.context_menus.add_list_row_actions)
        self.occurrence_table.set_type_changing(self.corrections.change_types)
        self.list_search_field.textChanged.connect(self.views.on_list_search_changed)

    # ----- Events and translations -------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:
        """Follow the last show/hide choice of the navigator, which may have been made in another episode."""
        self.navigator_layout.follow_saved_choice()
        super().showEvent(event)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.views.update_edit_hint()
        retranslate_script_tab_widgets(self)
        self.spelling.retranslate()
        self._update_file_name_label()
        self._update_format_summary()

    def _update_colors(self) -> None:
        """Apply the type colors of the current light/dark palette to the script text."""
        self.script_highlighter.update_colors(self.palette())

    def _update_format_summary(self) -> None:
        self.format_summary_label.setText(describe_script_format(self.state.corrected_script))

    def _update_file_name_label(self) -> None:
        """Where the script comes from ("Loading…" stays until the script is shown)."""
        if not self.loading.is_loading():
            self.file_name_label.setText(describe_script_source(self.state.source, self.state.is_text_edited))

    # ----- Showing the analysis ----------------------------------------------------

    def _show_new_script(self) -> None:
        """Display a script just opened or created, in the editor."""
        self._update_file_name_label()
        self.show_read_view_text()
        self._update_format_summary()
        self._refresh_analysis_views()
        self.views.set_display_mode(EDIT_MODE, reload_editor=True)
        self.spelling.follow_script(self.script_editor.get_elements())

    def _show_corrected_script(self) -> None:
        """Show the state's corrected script in every view."""
        self.script_highlighter.set_classified_lines(self.state.corrected_script.classified_lines)
        self._refresh_analysis_views()
        self._update_format_summary()

    def _refresh_analysis_views(self) -> None:
        """Feed the current (corrected) analysis to the text view, panels, buttons and lists."""
        corrected_script = self.state.corrected_script
        self.picks.forget()  # the lines may have moved
        self.script_text_view.set_classified_lines(corrected_script.classified_lines)
        self.scene_panel.set_scenes(list_scenes(corrected_script))
        self.character_panel.set_characters(corrected_script.character_names)
        self.character_overview.set_analyzed_script(
            corrected_script, self.state.character_decisions, self.project_knowledge
        )
        self.view_selector.set_counts(count_items_per_view(corrected_script))
        self.views.refresh_list()
        self.apply_character_highlight()
        self.spelling.refresh()  # the characters' names are accepted words

    def _on_script_imported(self, analyzed_script: AnalyzedScript, source: EpisodeSource) -> None:
        """A script file was analyzed: it becomes the episode's script, in the editor."""
        self.state.set_imported_script(analyzed_script, source)
        self.corrections.undo_stack.clear()
        self._show_new_script()
        self.episode_changed.emit()
        self.start_ai_type_refinement()

    def _on_editor_elements_changed(self) -> None:
        """The user typed: the analysis comes from the editor (types known, nothing guessed)."""
        if not self.state.is_text_edited and self.ai_refinement.is_running():
            self.ai_refinement.cancel()  # the AI result would be for the old text
        self.state.set_edited_elements(self.script_editor.get_elements(), self.renaming.renamed_line_texts)
        self.corrections.undo_stack.clear()
        self._show_corrected_script()
        self.views.refresh_proposed_names()
        self._update_file_name_label()
        self.episode_changed.emit()

    def _on_corrections_applied(self) -> None:
        """New corrections or decisions (or undone ones): show them, the project saves them."""
        text_cursor = self.script_text_view.textCursor()
        text_cursor.clearSelection()  # the user sees the new color right away
        self.script_text_view.setTextCursor(text_cursor)
        self._show_corrected_script()
        self.episode_changed.emit()

    def _on_ai_script_refined(self) -> None:
        """Show the AI's types."""
        self._show_corrected_script()
        self.episode_changed.emit()
        if self.views.display_mode != ORIGINAL_MODE and not self.state.is_text_edited:
            self.script_editor.set_elements(build_script_elements(self.state.corrected_script))  # nothing typed yet
            self.apply_character_highlight()
