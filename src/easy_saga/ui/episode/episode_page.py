"""One episode's page: its sections Script | Rushes | Sound design | Edit and Mix | Finish.

A section is a tab, or a node of the project tree (the user's choice): the tab bar lists only the
sections shown as tabs, and every section can be shown whatever its place. A tab dragged out goes
to the tree; a section node dropped on the page becomes a tab again.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QMenu, QTabBar, QVBoxLayout, QWidget

from easy_saga.core.episode.script.script_overview import CharacterStats, compute_character_stats
from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.docking.page_buttons import add_docking_action
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.montage.montage_sound_cues import list_montage_sound_cues
from easy_saga.core.episode.montage.script_places import list_place_lines, list_places
from easy_saga.core.episode.rushes.script_dialogs import list_dialog_lines
from easy_saga.core.project.project_characters import map_actor_ids_by_speaker
from easy_saga.core.project.project_model import Episode
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.navigation_element_drag import (
    SECTION_KEY_PREFIX,
    ElementDragStarter,
    ElementDropTarget,
    build_section_key,
)
from easy_saga.ui.episode.episode_preparation import EpisodePreparation
from easy_saga.ui.episode.finish.finish_section import FinishSection
from easy_saga.ui.episode.montage.montage_section import MontageSection
from easy_saga.ui.episode.montage.montage_tab import MontageInputs
from easy_saga.ui.episode.montage.reaper_project_picker import ReaperProjectPicker
from easy_saga.ui.episode.rushes.rushes_section import RushesSection
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.sound_design.sound_design_tab import SoundDesignTab

SCRIPT_SECTION, RUSHES_SECTION, SOUND_DESIGN_SECTION, MONTAGE_SECTION = "script", "rushes", "sound_design", "montage"
FINISH_SECTION = "finish"
SECTIONS = (SCRIPT_SECTION, RUSHES_SECTION, SOUND_DESIGN_SECTION, MONTAGE_SECTION, FINISH_SECTION)
# Go ▸ Script / Rushes / Sound design / Montage / Finish use these indexes (in SECTIONS order).
SCRIPT_TAB_INDEX, RUSHES_TAB_INDEX, SOUND_DESIGN_TAB_INDEX, MONTAGE_TAB_INDEX, FINISH_TAB_INDEX = range(5)
# Called with the right-click menu of a tab and its section, to add actions (e.g. Move to tree).
TabMenuExtender = Callable[[QMenu, str], None]


class EpisodePage(QWidget):
    """The Script, Rushes and Montage sections of the episode."""

    section_dropped = Signal(str)  # element key of a section node dropped here: show it as a tab

    def __init__(self, episode: Episode) -> None:
        super().__init__()
        self.setObjectName("EpisodePage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        # A section node of the tree (e.g. Rushes) dropped on the page becomes a tab.
        self.section_drop = ElementDropTarget(self, SECTION_KEY_PREFIX)
        self.section_drop.element_dropped.connect(self.section_dropped)
        self.selection = EpisodeSelection(self)  # the character and dialog chosen, whatever the feature
        self.script_tab = ScriptTab(episode, self.selection)
        # Title as last listed in the sidebar: a different one means the list must be refreshed.
        self.listed_title = episode.title
        self.rushes_section = RushesSection(
            episode.rush_paths, episode.rush_transcripts, episode.rush_gains, self.selection
        )
        self.rushes_tab = self.rushes_section.rushes_tab
        self.rushes_tab.dialog_linking.saved_signature = episode.linking_signature  # unchanged: no linking at opening
        self._give_script_to_rushes()
        self.script_tab.episode_changed.connect(self._on_script_changed)
        self.rushes_tab.script_line_requested.connect(self.show_script_line)
        self.sound_design_tab = SoundDesignTab(episode.sound_recommendations, selection=self.selection)
        self.sound_design_tab.set_script(self.script_tab.state.corrected_script)
        self.sound_design_tab.script_line_requested.connect(self.show_script_line)
        # The area of the chosen lines is in two features: each one shows the takes and the sounds.
        self.rushes_section.characters_tab.takes_area.add_source(self.sound_design_tab.proposals)
        self.sound_design_tab.proposals_area.add_source(self.rushes_section.characters_tab.takes_source)
        self.montage_section = self._build_montage_section(episode)
        self._give_sources_to_playhead_follow(episode)
        self._share_reaper_project()
        self.montage_tab = self.montage_section.before_tab  # the generation of the rough montage
        self.finish_section = self._build_finish_section(episode)
        self.recording_setups = EpisodeRecordingSetups()  # who speaks in the episode, and their actors
        self.preparation = EpisodePreparation(
            self,
            self.rushes_tab,
            self.rushes_section.characters_tab,
            self.montage_tab,
            self.sound_design_tab,
            self.rushes_section.takes_tab,
        )
        self._build_section_pages()
        self._build_tab_bar()
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page_layout.addWidget(self.preparation.bar)
        page_layout.addWidget(self.section_tab_bar)
        page_layout.addWidget(self.section_pages, stretch=1)
        self.set_tab_sections(list(SECTIONS))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def _build_section_pages(self) -> None:
        self.section_pages = AreaStack()
        self._sections = dict(
            zip(
                SECTIONS,
                (
                    self.script_tab,
                    self.rushes_section,
                    self.sound_design_tab,
                    self.montage_section,
                    self.finish_section,
                ),
                strict=True,
            )
        )
        for section_widget in self._sections.values():
            self.section_pages.addWidget(section_widget)
        self.section_pages.page_needed.connect(lambda page: self.show_section(self._get_section_of(page)))

    def _build_tab_bar(self) -> None:
        self.section_tab_bar = QTabBar()
        self.section_tab_bar.setDocumentMode(True)
        self.section_tab_bar.setExpanding(False)
        self.section_tab_bar.currentChanged.connect(self._on_section_tab_changed)
        self.section_tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.section_tab_bar.customContextMenuRequested.connect(self._show_tab_menu)
        self.tab_drag = ElementDragStarter(self, lambda _tab_bar, position: self._get_section_key_at(position))
        self.tab_drag.watch(self.section_tab_bar)  # a tab dragged (not clicked) leaves for the tree
        self.tab_drag.dropped_outside.connect(
            lambda key, position: self._sections[key.removeprefix(SECTION_KEY_PREFIX)].undock(position)
        )
        self._tab_sections: list[str] = []
        self._tab_menu_extender: TabMenuExtender | None = None

    def get_episode(self) -> Episode:
        """Everything the project saves about this episode: the script tab's part, the rushes and their transcripts,
        the sounds proposed for its sound cues, the Reaper projects written for it, the finished episode."""
        episode = replace(
            self.script_tab.get_episode(),
            rush_paths=self.rushes_tab.get_rush_paths(),
            rush_transcripts=self.rushes_tab.get_rush_transcripts(),
            rush_gains=self.rushes_tab.get_rush_gains(),
            linking_signature=self.rushes_tab.dialog_linking.saved_signature,
            sound_recommendations=self.sound_design_tab.get_sound_recommendations(),
            montage_project_paths=self.montage_section.montage_project_paths,
            plugin_chains=self.montage_section.plugin_chains.chains,
            followed_reaper_project=self.script_tab.playhead_follow.followed_path,
        )
        return self.finish_section.save_into(episode)

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The episode's characters (with their setups and actors): the Script tab shows the setups, the montage gives
        them folders (and knows them when tidying a Reaper project), the rushes' linking uses who plays whom, Finish
        proposes the actors as tags."""
        self.recording_setups = recording_setups
        self.script_tab.set_recording_setups(recording_setups)
        self.montage_tab.set_recording_setups(recording_setups)
        self.montage_section.ongoing_tab.set_recording_setups(recording_setups)
        self.montage_section.set_recording_setups(recording_setups)
        self.rushes_tab.set_project_characters(recording_setups.characters)

    def show_script_line(self, line_index: int) -> None:
        """A clip's dialog double-clicked in Rushes: Script ▸ Script, on that line (like the Characters tab does)."""
        self.show_section(SCRIPT_SECTION)
        self.script_tab.show_script_tab()
        self.script_tab.go_to_line(line_index)

    def _give_sources_to_playhead_follow(self, episode: Episode) -> None:
        """Script follows the playhead of the episode's Reaper projects, its clips linked through the rushes."""
        self.script_tab.playhead_follow.set_sources(
            episode.followed_reaper_project,
            lambda: self.montage_section.montage_project_paths,
            self.rushes_tab.get_rush_transcripts,
        )

    def _share_reaper_project(self) -> None:
        """One Reaper project for the episode: chosen in Script's Follow bar, Ongoing or Mapping, it is the others'
        (saved with the episode as the followed project)."""
        playhead_follow = self.script_tab.playhead_follow
        for picker in self._list_reaper_pickers():
            picker.project_opened.connect(
                lambda picker=picker: playhead_follow.follow_project(str(picker.project_path))
            )
        playhead_follow.followed_project_changed.connect(self._open_followed_project)
        self._open_followed_project()

    def _open_followed_project(self) -> None:
        """The episode's Reaper project opened in Ongoing and Mapping (unless they have it, or its file is gone)."""
        followed_path = self.script_tab.playhead_follow.followed_path
        project_path = Path(followed_path) if followed_path else None
        if project_path is None or not project_path.is_file():
            return
        for picker in self._list_reaper_pickers():
            if picker.project_path != project_path:
                picker.open_reaper_project(project_path)

    def _list_reaper_pickers(self) -> tuple[ReaperProjectPicker, ...]:
        return (self.montage_section.ongoing_tab.picker, self.montage_section.mapping_tab.picker)

    def _build_montage_section(self, episode: Episode) -> MontageSection:
        return MontageSection(
            self._read_montage_inputs,
            episode.montage_project_paths,
            self._read_character_stats,
            episode.plugin_chains,
            lambda: self.script_tab.get_episode().episode_id,
            lambda: list_places(self.script_tab.state.corrected_script),
        )

    def _build_finish_section(self, episode: Episode) -> FinishSection:
        finish_section = FinishSection(episode)
        finish_section.set_script(self.script_tab.state.corrected_script)
        finish_section.srt_page.read_casting = lambda: map_actor_ids_by_speaker(
            self.recording_setups.characters, self.script_tab.state.corrected_script.character_names
        )
        return finish_section

    def _read_character_stats(self) -> list[CharacterStats]:
        """The episode's characters as the script has them now (Edit and Mix ▸ Characters)."""
        return compute_character_stats(self.script_tab.state.corrected_script)

    def _read_montage_inputs(self) -> MontageInputs:
        """The script's dialogs and sound cues and the rushes as they are now, for the Montage tab."""
        return MontageInputs(
            self.script_tab.get_episode().title,
            list_dialog_lines(self.script_tab.state.corrected_script),
            self.rushes_tab.get_rush_transcripts(),
            dict(self.rushes_tab.get_rush_gains()),
            list_montage_sound_cues(
                self.script_tab.state.corrected_script, self.sound_design_tab.get_sound_recommendations()
            ),
            self.script_tab.get_episode().episode_id,
            self.montage_section.characters_tab.build_folder_plugins(),
            self.montage_section.build_montage_places(list_places(self.script_tab.state.corrected_script)),
            list_place_lines(self.script_tab.state.corrected_script),
        )

    def _on_script_changed(self) -> None:
        """The rushes' clips follow the script (linked to its dialogs, a moment after the typing stops); the Sound
        design tab lists its sounds again."""
        self._give_script_to_rushes()
        self.sound_design_tab.set_script(self.script_tab.state.corrected_script)
        self.finish_section.set_script(self.script_tab.state.corrected_script)

    def _give_script_to_rushes(self) -> None:
        """The chosen dialog follows at once: the lines a click gives are the new script's."""
        self.rushes_tab.set_script(self.script_tab.state.corrected_script)
        self.selection.follow_dialogs(self.rushes_tab.dialog_linking.dialog_lines)

    def set_tab_sections(self, tab_sections: list[str]) -> None:
        """The sections shown as tabs, in order (the others are in the tree or hidden)."""
        if tab_sections == self._tab_sections:
            return
        current_section = self.get_current_section()
        self._tab_sections = list(tab_sections)
        self.section_tab_bar.blockSignals(True)
        while self.section_tab_bar.count():
            self.section_tab_bar.removeTab(0)
        for _section in self._tab_sections:
            self.section_tab_bar.addTab("")
        self.section_tab_bar.blockSignals(False)
        self.retranslate()
        self.show_section(current_section)

    def set_tab_menu_extender(self, tab_menu_extender: TabMenuExtender) -> None:
        """Let the owner add actions to the right-click menu of a tab."""
        self._tab_menu_extender = tab_menu_extender

    def build_tab_menu(self, tab_index: int) -> QMenu:
        """The right-click menu of a tab (filled by the extender)."""
        tab_menu = QMenu(self)
        if 0 <= tab_index < len(self._tab_sections):
            add_docking_action(tab_menu, self._sections[self._tab_sections[tab_index]])
        if self._tab_menu_extender is not None and 0 <= tab_index < len(self._tab_sections):
            self._tab_menu_extender(tab_menu, self._tab_sections[tab_index])
        return tab_menu

    def show_section(self, section: str) -> None:
        """Show Script, Rushes or Montage, whether it is a tab or a tree node."""
        self.section_pages.setCurrentWidget(self._sections[section])
        section = self.get_current_section()  # unchanged when the section is open elsewhere: brought to the front
        is_tab = section in self._tab_sections
        if is_tab:
            self.section_tab_bar.blockSignals(True)
            self.section_tab_bar.setCurrentIndex(self._tab_sections.index(section))
            self.section_tab_bar.blockSignals(False)
        # A tab bar of one tab is useless; when the shown section is a tree node, no tab would be right.
        self.section_tab_bar.setVisible(is_tab and len(self._tab_sections) > 1)

    def show_default_section(self) -> None:
        """The episode node clicked: its current section if it is a tab, else its first tab (else Script)."""
        if self.get_current_section() in self._tab_sections or not self._tab_sections:
            self.show_section(self.get_current_section() if self._tab_sections else SCRIPT_SECTION)
        else:
            self.show_section(self._tab_sections[0])

    def show_tab(self, tab_index: int) -> None:
        """Go ▸ Script / Rushes / Sound design / Montage / Finish (SCRIPT_TAB_INDEX…)."""
        self.show_section(SECTIONS[tab_index])

    def get_current_section(self) -> str:
        """The key of the feature shown (script, rushes, sounds, montage, finish)."""
        return self._get_section_of(self.section_pages.currentWidget())

    def _get_section_of(self, section_page: QWidget) -> str:
        return next(section for section, widget in self._sections.items() if widget is section_page)

    def get_current_tab_index(self) -> int:
        """The index of the feature shown."""
        return self.section_pages.currentIndex()

    def retranslate(self) -> None:
        section_titles = {
            SCRIPT_SECTION: self.tr("Script"),
            RUSHES_SECTION: self.tr("Rushes"),
            SOUND_DESIGN_SECTION: self.tr("Sound design"),
            MONTAGE_SECTION: self.tr("Edit and Mix"),
            FINISH_SECTION: self.tr("Finish"),
        }
        for tab_index, section in enumerate(self._tab_sections):
            self.section_tab_bar.setTabText(tab_index, section_titles[section])

    def _show_tab_menu(self, menu_position: QPoint) -> None:
        tab_menu = self.build_tab_menu(self.section_tab_bar.tabAt(menu_position))
        show_menu(tab_menu, self.section_tab_bar.mapToGlobal(menu_position))

    # ----- Drag and drop between the tabs and the project tree ------------------

    def _get_section_key_at(self, tab_bar_position: QPoint) -> str | None:
        tab_index = self.section_tab_bar.tabAt(tab_bar_position)
        if 0 <= tab_index < len(self._tab_sections):
            return build_section_key(self._tab_sections[tab_index])
        return None

    def _on_section_tab_changed(self, tab_index: int) -> None:
        if 0 <= tab_index < len(self._tab_sections):
            self.show_section(self._tab_sections[tab_index])
