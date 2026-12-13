"""The episodes of the project, one page each (Script | Rushes | Montage), one shown at a time.

The navigation sidebar lists them: it adds, renames, reorders and removes episodes through
this class. Scripts dropped or chosen in an episode go to it when it is still empty, else
each one becomes a new episode.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMessageBox, QStackedWidget

from easy_saga.core.episode.montage.plugin_chains import EpisodeChains
from easy_saga.core.episode.script.script_overview import list_sound_design_texts
from easy_saga.core.project.project_model import Episode, build_empty_episode
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.core.episode.script.character_suggestions import ProjectNameKnowledge
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.ui.episode.episode_page import SECTIONS, EpisodePage, TabMenuExtender
from easy_saga.ui.episode.episode_tag_context import ProjectIdentity, ProjectIdentityReader, build_tag_context
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.script.script_view_selector import VIEW_KEYS, ButtonMenuExtender


class EpisodePages(QStackedWidget):
    """One EpisodePage per episode, in project order; the current one is shown."""

    episodes_changed = Signal()  # an episode was added, removed, renamed or moved
    current_episode_changed = Signal(str)  # episode id now shown
    page_removal_started = Signal(object)  # EpisodePage, before it is removed
    episode_changed = Signal(str)  # episode id whose content changed
    ai_analysis_requested = Signal()
    speech_settings_requested = Signal()  # a rush's or Livetyping's link to Tools > Rush analysis…
    sound_library_requested = Signal()  # Sound design's button
    layout_editing_requested = Signal(object, bool)  # (layout, is_new)
    setup_created = Signal(str, str, str)  # character id, marker, setup name
    marker_added_to_setup = Signal(str, str, str)  # character id, marker, setup id
    marker_staged = Signal(str, str)  # character id, marker (not a setup)
    element_dropped_as_tab = Signal(str)  # element key of a tree node dropped on a page or the list buttons
    character_color_chosen = Signal(str, str)  # character name, own highlight color ("" for the selection colors)
    highlight_settings_requested = Signal()
    reaper_settings_requested = Signal()  # Script's "Nothing comes from Reaper" message
    character_rename_requested = Signal(str)  # character name: "Rename…" in an episode
    character_rename_typed = Signal(str, str)  # old name, new name typed in place (a table cell)
    dictionary_word_added = Signal(str)  # a word added to the project's spelling dictionary (from a script)
    characters_merge_requested = Signal(str, str)  # merged name, kept name ("Same character" in an episode)
    reaper_track_kinds_saved = Signal(object)  # tuple[(kind key, kind value)]: kinds of Reaper tracks to remember

    def __init__(self) -> None:
        super().__init__()
        self._custom_layouts: tuple[ScriptPageLayout, ...] = ()
        self._dictionary_words: tuple[str, ...] = ()
        self.read_project_identity: ProjectIdentityReader = (
            ProjectIdentity  # the saga's name and actors (Finish ▸ Tags)
        )
        self._project_folder: Path | None = None  # where the Reaper projects' backups go (None: not saved yet)
        self._reaper_track_kinds: tuple[tuple[str, str], ...] = ()
        self._highlight_own_colors: dict[str, str] = {}  # given to the episodes added later too
        # What the user shows as tabs (the other sections and lists are in the project tree or hidden).
        self._tab_sections: list[str] = list(SECTIONS)
        self._shown_list_views: list[str] = list(VIEW_KEYS)
        self._tab_menu_extender: TabMenuExtender | None = None
        self._button_menu_extender: ButtonMenuExtender | None = None
        self.currentChanged.connect(self._on_current_page_changed)

    # ----- Episodes ---------------------------------------------------------

    def set_episodes(self, episodes: tuple[Episode, ...], custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """Show the episodes of an opened project (an empty episode if it has none)."""
        self._custom_layouts = custom_layouts
        while self.count():
            self._remove_page_at(0)
        for episode in episodes:
            self._add_episode_page(episode)
        if not episodes:
            self.add_new_episode()
        self.setCurrentIndex(0)

    def list_episodes(self) -> tuple[Episode, ...]:
        """The episodes in tab order, as they are now."""
        return tuple(self.get_episode_page(tab_index).get_episode() for tab_index in range(self.count()))

    def get_episode_page(self, page_index: int) -> EpisodePage:
        """The page of the episode at that index."""
        return self.widget(page_index)

    def get_script_tab(self, page_index: int) -> ScriptTab:
        """The Script tab of the episode at that index."""
        return self.get_episode_page(page_index).script_tab

    def get_current_episode_page(self) -> EpisodePage:
        """The page of the episode shown."""
        return self.currentWidget()

    def get_current_script_tab(self) -> ScriptTab:
        """The Script tab of the episode shown."""
        return self.get_current_episode_page().script_tab

    def get_episode_title(self, page_index: int) -> str:
        """The title of the episode at that index."""
        return self.get_script_tab(page_index).get_title()

    def set_tab_choices(self, tab_sections: list[str], shown_list_views: list[str]) -> None:
        """The sections shown as tabs and the Script lists shown as view buttons, in every episode."""
        self._tab_sections, self._shown_list_views = list(tab_sections), list(shown_list_views)
        for page_index in range(self.count()):
            self._apply_tab_choices(self.get_episode_page(page_index))

    def set_menu_extenders(self, tab_menu_extender: TabMenuExtender, button_menu_extender: ButtonMenuExtender) -> None:
        """Right-click menus of the section tabs and list buttons of every episode (e.g. Move to tree)."""
        self._tab_menu_extender, self._button_menu_extender = tab_menu_extender, button_menu_extender
        for page_index in range(self.count()):
            self._apply_tab_choices(self.get_episode_page(page_index))

    def list_episode_scenes(self) -> dict[str, list[tuple[str, int]]]:
        """Episode id -> (title, line index) of its scenes (for the project tree)."""
        return {
            self.get_script_tab(page_index).get_episode().episode_id: self.get_script_tab(page_index).list_scenes()
            for page_index in range(self.count())
        }

    def list_sound_design_texts(self) -> tuple[list[str], frozenset[str]]:
        """The sound-design lines of every episode, and the characters' names (words that are no sound)."""
        scripts = [self.get_script_tab(page_index).state.corrected_script for page_index in range(self.count())]
        texts = [text for script in scripts for text in list_sound_design_texts(script)]
        names = frozenset(name for script in scripts for name in script.character_names)
        return texts, names

    def list_episode_titles(self) -> list[tuple[str, str]]:
        """(episode id, title) of each episode, in order (for the sidebar)."""
        return [
            (self.get_script_tab(page_index).get_episode().episode_id, self.get_episode_title(page_index))
            for page_index in range(self.count())
        ]

    def find_script_tab(self, episode_id: str) -> ScriptTab | None:
        """The Script tab of the episode of that id, or None when it is not open."""
        episode_page = self._find_episode_page(episode_id)
        return episode_page.script_tab if episode_page is not None else None

    def show_episode(self, episode_id: str, tab_index: int | None = None) -> None:
        """Show this episode (and one of its tabs: Script, Rushes, Montage)."""
        episode_page = self._find_episode_page(episode_id)
        if episode_page is None:
            return
        self.setCurrentWidget(episode_page)
        if tab_index is not None:
            episode_page.show_tab(tab_index)

    def show_neighbor_episode(self, step: int) -> None:
        """Previous (-1) or next (1) episode, wrapping around."""
        if self.count():
            self.setCurrentIndex((self.currentIndex() + step) % self.count())

    def rename_episode(self, episode_id: str, title: str) -> None:
        """Rename the episode when it is open; a blank title changes nothing."""
        script_tab = self.find_script_tab(episode_id)
        if script_tab is not None and title.strip():
            script_tab.set_title(title.strip())

    def reorder_episodes(self, episode_ids: list[str]) -> None:
        """Put the episodes in this order (ids of all the episodes)."""
        current_page = self.currentWidget()
        pages_by_id = {
            self.get_script_tab(page_index).get_episode().episode_id: self.get_episode_page(page_index)
            for page_index in range(self.count())
        }
        for target_index, episode_id in enumerate(episode_ids):
            episode_page = pages_by_id.get(episode_id)
            if episode_page is not None and self.indexOf(episode_page) != target_index:
                self.removeWidget(episode_page)
                self.insertWidget(target_index, episode_page)
        self.setCurrentWidget(current_page)
        self.episodes_changed.emit()

    def add_new_episode(self) -> ScriptTab:
        """A new empty episode, shown, ready to type in."""
        episode_page = self._add_episode_page(build_empty_episode(self._build_new_episode_title()))
        self.setCurrentWidget(episode_page)
        episode_page.script_tab.script_editor.setFocus()
        self.episodes_changed.emit()
        return episode_page.script_tab

    def import_script_files(self, script_paths: list[Path]) -> None:
        """Each script becomes an episode named after its file (the current one if it is still empty)."""
        for script_path in script_paths:
            current_tab = self.get_current_script_tab()
            script_tab = current_tab if current_tab is not None and current_tab.is_empty() else self.add_new_episode()
            script_tab.set_title(script_path.stem)
            script_tab.loading.open_script_file(script_path)
            self.show_episode(script_tab.get_episode().episode_id)
        self.episodes_changed.emit()

    def set_custom_layouts(self, custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own layouts changed: offer them in every episode."""
        self._custom_layouts = custom_layouts
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).set_custom_layouts(custom_layouts)

    def set_dictionary_words(self, dictionary_words: tuple[str, ...]) -> None:
        """The project's spelling dictionary changed: every episode accepts its words."""
        self._dictionary_words = dictionary_words
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).spelling.set_dictionary_words(dictionary_words)

    def set_project_folder(self, project_folder: Path | None) -> None:
        """The project was opened or saved (None: not saved yet): Edit and Mix ▸ Ongoing keeps its backups there."""
        self._project_folder = project_folder
        for page_index in range(self.count()):
            self.get_episode_page(page_index).montage_section.set_project_folder(project_folder)

    def set_reaper_track_kinds(self, reaper_track_kinds: tuple[tuple[str, str], ...]) -> None:
        """The kinds of Reaper tracks the project remembers: every episode's Edit and Mix ▸ Ongoing recognizes them."""
        self._reaper_track_kinds = reaper_track_kinds
        for page_index in range(self.count()):
            self.get_episode_page(page_index).montage_section.ongoing_tab.set_saved_track_kinds(reaper_track_kinds)

    def set_project_name_knowledge(self, knowledge_by_episode_id: dict[str, ProjectNameKnowledge]) -> None:
        """Give each episode what the other episodes know about character names."""
        for tab_index in range(self.count()):
            script_tab = self.get_script_tab(tab_index)
            episode_id = script_tab.get_episode().episode_id
            script_tab.set_project_name_knowledge(knowledge_by_episode_id.get(episode_id, ProjectNameKnowledge()))

    def flush_pending_edits(self) -> None:
        """Take into account what was typed in the last 0.5 s, in every episode."""
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).flush_pending_edits()

    def rename_character(self, old_name: str, new_name: str, other_old_names: tuple[str, ...] = ()) -> None:
        """Rewrite the character's cue lines in every episode (also those of its other names)."""
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).rename_character(old_name, new_name, other_old_names)

    def set_highlight_own_colors(self, own_colors: dict[str, str]) -> None:
        """The highlight colors the user gave to characters (character name -> color), for every episode."""
        self._highlight_own_colors = dict(own_colors)
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).set_highlight_own_colors(own_colors)

    def set_highlight_slot_colors(self, slot_colors: list[str]) -> None:
        """The selection colors of the settings changed: every episode uses them."""
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).set_highlight_slot_colors(slot_colors)

    def set_recording_setups(self, setups_by_episode_id: dict[str, EpisodeRecordingSetups]) -> None:
        """Give each episode the recording setups of its characters."""
        for tab_index in range(self.count()):
            episode_id = self.get_script_tab(tab_index).get_episode().episode_id
            episode_page = self.get_episode_page(tab_index)
            episode_page.set_recording_setups(setups_by_episode_id.get(episode_id, EpisodeRecordingSetups()))

    def start_waiting_rushes(self) -> None:
        """A model is ready (or the automatic analysis turned on): every episode starts the rushes that waited."""
        for page_index in range(self.count()):
            self.get_episode_page(page_index).rushes_tab.start_waiting_rushes()

    def link_rushes_again(self) -> None:
        """The linking was adjusted (Tools > Rush analysis…): every episode links its rushes' clips again."""
        for page_index in range(self.count()):
            self.get_episode_page(page_index).rushes_tab.dialog_linking.schedule()

    def start_ai_type_refinement(self) -> None:
        """Tools > Re-analyze with AI: the current episode."""
        self.get_current_script_tab().start_ai_type_refinement()

    def stop_ai_type_refinement(self) -> None:
        """Stop the AI refinement of every open episode."""
        for tab_index in range(self.count()):
            self.get_script_tab(tab_index).stop_ai_type_refinement()

    def close_current_episode(self) -> None:
        """Close the episode shown."""
        self.remove_episode(self.get_current_script_tab().get_episode().episode_id)

    def remove_episode(self, episode_id: str) -> None:
        """Remove an episode from the project, after asking (unless it is empty)."""
        episode_page = self._find_episode_page(episode_id)
        if episode_page is None:
            return
        script_tab = episode_page.script_tab
        if not script_tab.is_empty():
            answer = QMessageBox.question(
                self,
                self.tr("Remove episode"),
                self.tr(
                    "Remove “{0}” from the project? Its script and analysis will be deleted at the next save."
                ).format(script_tab.get_title()),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._remove_page_at(self.indexOf(episode_page))
        if not self.count():
            self.add_new_episode()
        self.episodes_changed.emit()

    # ----- Pages ------------------------------------------------------------

    def _list_episodes_chains(self) -> list[EpisodeChains]:
        """Every episode's plugin lists, in the project's order (Edit and Mix ▸ Characters re-uses them)."""
        return [
            EpisodeChains(
                self.get_script_tab(page_index).get_episode().episode_id,
                self.get_script_tab(page_index).get_title(),
                self.get_episode_page(page_index).montage_section.plugin_chains.chains,
            )
            for page_index in range(self.count())
        ]

    def _find_episode_page(self, episode_id: str) -> EpisodePage | None:
        for page_index in range(self.count()):
            if self.get_script_tab(page_index).get_episode().episode_id == episode_id:
                return self.get_episode_page(page_index)
        return None

    def _on_current_page_changed(self, page_index: int) -> None:
        if page_index >= 0:
            self.get_episode_page(page_index).preparation.start()  # once: then its tabs switch at once
            self.current_episode_changed.emit(self.get_script_tab(page_index).get_episode().episode_id)

    def _add_episode_page(self, episode: Episode) -> EpisodePage:
        episode_page = EpisodePage(episode)
        script_tab = episode_page.script_tab
        script_tab.set_custom_layouts(self._custom_layouts)
        script_tab.spelling.set_dictionary_words(self._dictionary_words)
        script_tab.spelling.dictionary_word_added.connect(self.dictionary_word_added)
        ongoing_tab = episode_page.montage_section.ongoing_tab
        episode_page.montage_section.set_project_folder(self._project_folder)
        ongoing_tab.set_saved_track_kinds(self._reaper_track_kinds)
        ongoing_tab.track_kinds_saved.connect(self.reaper_track_kinds_saved)
        script_tab.episode_changed.connect(lambda page=episode_page: self._on_episode_page_changed(page))
        episode_page.rushes_tab.rushes_changed.connect(lambda page=episode_page: self._on_episode_page_changed(page))
        episode_page.sound_design_tab.recommendations_changed.connect(
            lambda page=episode_page: self._on_episode_page_changed(page)
        )
        plugin_chains = episode_page.montage_section.plugin_chains
        plugin_chains.read_episodes_chains = self._list_episodes_chains  # re-use across episodes
        plugin_chains.changed.connect(lambda page=episode_page: self._on_episode_page_changed(page))
        episode_page.montage_section.generated_projects_changed.connect(
            lambda page=episode_page: self._on_episode_page_changed(page)
        )
        episode_page.sound_design_tab.sound_library_requested.connect(self.sound_library_requested)
        self._connect_finish_section(episode_page)
        script_tab.script_files_chosen.connect(self.import_script_files)
        script_tab.ai_analysis_requested.connect(self.ai_analysis_requested)
        script_tab.speech_settings_requested.connect(self.speech_settings_requested)
        episode_page.rushes_tab.speech_settings_requested.connect(self.speech_settings_requested)
        script_tab.layout_editing_requested.connect(self.layout_editing_requested)
        script_tab.set_highlight_own_colors(self._highlight_own_colors)
        script_tab.character_color_chosen.connect(self.character_color_chosen)
        script_tab.highlight_settings_requested.connect(self.highlight_settings_requested)
        script_tab.playhead_follow.reaper_settings_requested.connect(self.reaper_settings_requested)
        script_tab.playhead_follow.followed_project_changed.connect(
            lambda page=episode_page: self._on_episode_page_changed(page)
        )
        script_tab.character_rename_requested.connect(self.character_rename_requested)
        script_tab.character_rename_typed.connect(self.character_rename_typed)
        script_tab.characters_merge_requested.connect(self.characters_merge_requested)
        episode_page.section_dropped.connect(self.element_dropped_as_tab)
        script_tab.view_selector.list_dropped.connect(self.element_dropped_as_tab)
        character_overview = script_tab.character_overview
        character_overview.setup_created.connect(self.setup_created)
        character_overview.marker_added_to_setup.connect(self.marker_added_to_setup)
        character_overview.marker_staged.connect(self.marker_staged)
        self._apply_tab_choices(episode_page)
        self.addWidget(episode_page)
        return episode_page

    def _connect_finish_section(self, episode_page: EpisodePage) -> None:
        """Finish proposes tags from the project and the earlier episodes; its changes are saved."""
        finish_section = episode_page.finish_section
        finish_section.tags_page.read_context = lambda: build_tag_context(
            self, episode_page, self.read_project_identity
        )
        finish_section.changed.connect(lambda: self._on_episode_page_changed(episode_page))
        finish_section.srt_page.analysis_settings_requested.connect(self.speech_settings_requested)

    def _apply_tab_choices(self, episode_page: EpisodePage) -> None:
        episode_page.set_tab_sections(self._tab_sections)
        episode_page.script_tab.view_selector.set_shown_views(self._shown_list_views)
        if self._tab_menu_extender is not None:
            episode_page.set_tab_menu_extender(self._tab_menu_extender)
            episode_page.script_tab.view_selector.set_button_menu_extender(self._button_menu_extender)

    def _on_episode_page_changed(self, episode_page: EpisodePage) -> None:
        """A new title is a change of the episode list (the sidebar shows it); always tell the project."""
        script_tab = episode_page.script_tab
        if episode_page.listed_title != script_tab.get_title():
            episode_page.listed_title = script_tab.get_title()
            self.episodes_changed.emit()
        self.episode_changed.emit(script_tab.get_episode().episode_id)

    def _remove_page_at(self, page_index: int) -> None:
        episode_page = self.get_episode_page(page_index)
        self.page_removal_started.emit(episode_page)
        episode_page.script_tab.blockSignals(True)  # a removed episode no longer changes the project
        episode_page.script_tab.stop_ai_type_refinement()
        self.removeWidget(episode_page)
        episode_page.deleteLater()

    def _build_new_episode_title(self) -> str:
        """ "Episode N", with the first N not used by another episode."""
        used_titles = {self.get_episode_title(page_index) for page_index in range(self.count())}
        episode_number = self.count() + 1
        while self.tr("Episode {0}").format(episode_number) in used_titles:
            episode_number += 1
        return self.tr("Episode {0}").format(episode_number)
