"""Rushes ▸ Characters: the characters, the chosen one's dialogs with their number of takes, and the takes of the
chosen lines (listen, set the kind, correct the text, unlink).

Built like Script ▸ Characters: the lists on the left (`character_dialog_lists.py`), the area of the chosen lines on
the right (`ui/common/line_sounds/`), which gets the takes from `takes_source.py`.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout

from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.line_sounds.line_sounds_area import LineSoundsArea
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.rushes.characters.character_dialog_lists import CharacterDialogLists
from easy_saga.ui.episode.rushes.characters.takes_source import TakesSource
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab

_SPLITTER_SIZES = [650, 450]  # as Script ▸ Characters


class RushCharactersTab(DockableArea):
    """The takes of each dialog of the script, by character."""

    def __init__(self, rushes_tab: RushesTab, selection: EpisodeSelection) -> None:
        super().__init__("rushes.characters", has_title_bar=False)
        self._rushes_tab = rushes_tab
        self._needs_refresh = True
        self._is_refreshing = False
        self.dialog_lists = CharacterDialogLists(selection)
        self.takes_source = TakesSource(rushes_tab, self)
        self.takes_source.changed.connect(self._on_takes_changed)
        self.takes_area = LineSoundsArea("rushes.characters.takes", selection)
        self.takes_area.add_source(self.takes_source)
        self.takes_panel = self.takes_area.panel
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(self.dialog_lists)
        main_splitter.addWidget(self.takes_area.home)
        remember_splitter_sizes(main_splitter, "rushes/characters_splitter_state", _SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)
        install_space_to_play(self)  # Space: the take used last

    def refresh(self) -> None:
        """Count the takes again and show the same character and dialog (if they are still there)."""
        self._is_refreshing = True
        self.takes_source.reload()
        self._is_refreshing = False
        self._show_lists()

    def count_characters(self) -> int:
        """Characters who have dialogs (the count on the feature's Characters button)."""
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        return len({speaker for dialog_line in dialog_lines for speaker in dialog_line.speakers})

    def select_character(self, speaker: str) -> None:
        """Choose that character in the episode."""
        self.dialog_lists.select_character(speaker)

    def choose_dialog(self, row: int) -> None:
        """Show the takes of the dialog on this row of the dialogs list."""
        self.dialog_lists.choose_dialog_at(row)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if self._needs_refresh:
            self._show_lists()

    def _show_lists(self) -> None:
        self._needs_refresh = False
        self.dialog_lists.set_dialogs(self.takes_source.get_dialog_lines(), self.takes_source.get_takes_by_dialog())

    def _on_takes_changed(self) -> None:
        if self._is_refreshing:
            return
        self._needs_refresh = True
        if self.is_shown_anywhere():
            self._show_lists()
