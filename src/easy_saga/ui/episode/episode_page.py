"""One episode's page: its sections Script | Rushes | Montage.

A section is a tab, or a node of the project tree (the user's choice): the tab bar lists only the
sections shown as tabs, and every section can be shown whatever its place. A tab dragged out goes
to the tree; a section node dropped on the page becomes a tab again.
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QMenu, QStackedWidget, QTabBar, QVBoxLayout, QWidget

from easy_saga.ui.common.theme.style_state import set_style_state
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.rushes.script_dialogs import list_dialog_lines
from easy_saga.core.project.project_model import Episode
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.navigation_element_drag import (
    SECTION_KEY_PREFIX,
    build_section_key,
    is_drag_distance,
    read_dragged_element,
    start_element_drag,
)
from easy_saga.ui.episode.episode_preparation import EpisodePreparation
from easy_saga.ui.episode.montage.montage_tab import MontageInputs, MontageTab
from easy_saga.ui.episode.rushes.rushes_section import RushesSection
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.sound_design.sound_design_tab import SoundDesignTab

SCRIPT_SECTION, RUSHES_SECTION, SOUND_DESIGN_SECTION, MONTAGE_SECTION = "script", "rushes", "sound_design", "montage"
SECTIONS = (SCRIPT_SECTION, RUSHES_SECTION, SOUND_DESIGN_SECTION, MONTAGE_SECTION)
# Go ▸ Script / Rushes / Sound design / Montage use these indexes (in SECTIONS order).
SCRIPT_TAB_INDEX, RUSHES_TAB_INDEX, SOUND_DESIGN_TAB_INDEX, MONTAGE_TAB_INDEX = range(4)
# Called with the right-click menu of a tab and its section, to add actions (e.g. Move to tree).
TabMenuExtender = Callable[[QMenu, str], None]


class EpisodePage(QWidget):
    """The Script, Rushes and Montage sections of the episode."""

    section_dropped = Signal(str)  # element key of a section node dropped here: show it as a tab

    def __init__(self, episode: Episode) -> None:
        super().__init__()
        self.setObjectName("EpisodePage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        self.setAcceptDrops(True)
        self._tab_press_position: QPoint | None = None
        self.script_tab = ScriptTab(episode)
        # Title as last listed in the sidebar: a different one means the list must be refreshed.
        self.listed_title = episode.title
        self.rushes_section = RushesSection(episode.rush_paths, episode.rush_transcripts, episode.rush_gains)
        self.rushes_tab = self.rushes_section.rushes_tab
        self.rushes_tab.dialog_linking.saved_signature = episode.linking_signature  # unchanged: no linking at opening
        self.rushes_tab.set_script(self.script_tab.state.corrected_script)
        self.script_tab.episode_changed.connect(self._on_script_changed)
        self.rushes_tab.script_line_requested.connect(self.show_script_line)
        self.sound_design_tab = SoundDesignTab(episode.sound_recommendations)
        self.sound_design_tab.set_script(self.script_tab.state.corrected_script)
        self.sound_design_tab.script_line_requested.connect(self.show_script_line)
        self.montage_tab = MontageTab(self._read_montage_inputs)
        self.preparation = EpisodePreparation(
            self,
            self.rushes_tab,
            self.rushes_section.characters_tab,
            self.montage_tab,
            self.sound_design_tab,
            self.rushes_section.takes_tab,
        )
        self.section_pages = QStackedWidget()
        for section_widget in (self.script_tab, self.rushes_section, self.sound_design_tab, self.montage_tab):
            self.section_pages.addWidget(section_widget)
        self.section_tab_bar = QTabBar()
        self.section_tab_bar.setDocumentMode(True)
        self.section_tab_bar.setExpanding(False)
        self.section_tab_bar.currentChanged.connect(self._on_section_tab_changed)
        self.section_tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.section_tab_bar.customContextMenuRequested.connect(self._show_tab_menu)
        self.section_tab_bar.installEventFilter(self)  # dragging a tab out to the tree
        self._tab_sections: list[str] = []
        self._tab_menu_extender: TabMenuExtender | None = None
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page_layout.addWidget(self.preparation.bar)
        page_layout.addWidget(self.section_tab_bar)
        page_layout.addWidget(self.section_pages, stretch=1)
        self.set_tab_sections(list(SECTIONS))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_episode(self) -> Episode:
        """Everything the project saves about this episode: the script tab's part, the rushes and their transcripts,
        the sounds proposed for its sound cues."""
        return replace(
            self.script_tab.get_episode(),
            rush_paths=self.rushes_tab.get_rush_paths(),
            rush_transcripts=self.rushes_tab.get_rush_transcripts(),
            rush_gains=self.rushes_tab.get_rush_gains(),
            linking_signature=self.rushes_tab.dialog_linking.saved_signature,
            sound_recommendations=self.sound_design_tab.get_sound_recommendations(),
        )

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The episode's characters (with their setups and actors): the Script tab shows the setups, the montage gives
        them folders, the rushes' linking uses who plays whom."""
        self.script_tab.set_recording_setups(recording_setups)
        self.montage_tab.set_recording_setups(recording_setups)
        self.rushes_tab.set_project_characters(recording_setups.characters)

    def show_script_line(self, line_index: int) -> None:
        """A clip's dialog double-clicked in Rushes: Script ▸ Script, on that line (like the Characters tab does)."""
        self.show_section(SCRIPT_SECTION)
        self.script_tab.show_script_tab()
        self.script_tab.go_to_line(line_index)

    def _read_montage_inputs(self) -> MontageInputs:
        """The script's dialogs and the rushes as they are now, for the Montage tab."""
        return MontageInputs(
            self.script_tab.get_episode().title,
            list_dialog_lines(self.script_tab.state.corrected_script),
            self.rushes_tab.get_rush_transcripts(),
            dict(self.rushes_tab.get_rush_gains()),
        )

    def _on_script_changed(self) -> None:
        """The rushes' clips follow the script (linked to its dialogs, a moment after the typing stops); the Sound
        design tab lists its sounds again."""
        self.rushes_tab.set_script(self.script_tab.state.corrected_script)
        self.sound_design_tab.set_script(self.script_tab.state.corrected_script)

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
        if self._tab_menu_extender is not None and 0 <= tab_index < len(self._tab_sections):
            self._tab_menu_extender(tab_menu, self._tab_sections[tab_index])
        return tab_menu

    def show_section(self, section: str) -> None:
        """Show Script, Rushes or Montage, whether it is a tab or a tree node."""
        self.section_pages.setCurrentIndex(SECTIONS.index(section))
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
        """Go ▸ Script / Rushes / Sound design / Montage (SCRIPT_TAB_INDEX…)."""
        self.show_section(SECTIONS[tab_index])

    def get_current_section(self) -> str:
        return SECTIONS[self.section_pages.currentIndex()]

    def get_current_tab_index(self) -> int:
        return self.section_pages.currentIndex()

    def retranslate(self) -> None:
        section_titles = {
            SCRIPT_SECTION: self.tr("Script"),
            RUSHES_SECTION: self.tr("Rushes"),
            SOUND_DESIGN_SECTION: self.tr("Sound design"),
            MONTAGE_SECTION: self.tr("Montage"),
        }
        for tab_index, section in enumerate(self._tab_sections):
            self.section_tab_bar.setTabText(tab_index, section_titles[section])

    def _show_tab_menu(self, menu_position: QPoint) -> None:
        tab_menu = self.build_tab_menu(self.section_tab_bar.tabAt(menu_position))
        if not tab_menu.isEmpty():
            tab_menu.exec(self.section_tab_bar.mapToGlobal(menu_position))
        tab_menu.deleteLater()

    # ----- Drag and drop between the tabs and the project tree ------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """A tab dragged (not clicked) leaves for the tree: the drag carries its section."""
        if watched is self.section_tab_bar and isinstance(event, QMouseEvent):
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._tab_press_position = event.position().toPoint()
            elif event.type() == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                if is_drag_distance(self._tab_press_position, event.position().toPoint()):
                    self._start_tab_drag(self.section_tab_bar.tabAt(self._tab_press_position))
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._tab_press_position = None
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Only a section node of the tree (e.g. Rushes) can be dropped on the page, to become a tab."""
        if not _get_dragged_section_key(event):
            event.ignore()
            return
        set_style_state(self, "dropTarget", True)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QEvent) -> None:
        set_style_state(self, "dropTarget", False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        set_style_state(self, "dropTarget", False)
        section_key = _get_dragged_section_key(event)
        if section_key:
            event.acceptProposedAction()
            self.section_dropped.emit(section_key)

    def _start_tab_drag(self, tab_index: int) -> None:
        self._tab_press_position = None
        if 0 <= tab_index < len(self._tab_sections):
            start_element_drag(self.section_tab_bar, build_section_key(self._tab_sections[tab_index]))

    def _on_section_tab_changed(self, tab_index: int) -> None:
        if 0 <= tab_index < len(self._tab_sections):
            self.show_section(self._tab_sections[tab_index])


def _get_dragged_section_key(event: QDragEnterEvent | QDropEvent) -> str | None:
    element_key = read_dragged_element(event.mimeData())
    return element_key if element_key and element_key.startswith(SECTION_KEY_PREFIX) else None
