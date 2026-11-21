"""The Rushes feature of an episode: its tabs, Rushes (the audio files) and Characters (the takes of each dialog)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStackedWidget, QTabBar, QVBoxLayout, QWidget

from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.rushes.characters.rush_characters_tab import RushCharactersTab
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab

RUSHES_TAB_INDEX, CHARACTERS_TAB_INDEX = range(2)


class RushesSection(QWidget):
    """A tab bar over the two tabs of the feature; the Characters tab works on the Rushes tab's transcripts."""

    def __init__(self, rush_paths: tuple[str, ...], rush_transcripts: tuple[RushTranscript, ...]) -> None:
        super().__init__()
        self.rushes_tab = RushesTab(rush_paths, rush_transcripts)
        self.characters_tab = RushCharactersTab(self.rushes_tab)
        self.tab_bar = QTabBar()
        self.tab_bar.setDocumentMode(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.addTab("")
        self.tab_bar.addTab("")
        self.tab_pages = QStackedWidget()
        self.tab_pages.addWidget(self.rushes_tab)
        self.tab_pages.addWidget(self.characters_tab)
        self.tab_bar.currentChanged.connect(self.tab_pages.setCurrentIndex)
        section_layout = QVBoxLayout(self)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(0)
        section_layout.addWidget(self.tab_bar, alignment=Qt.AlignmentFlag.AlignLeft)
        section_layout.addWidget(self.tab_pages, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_tab(self, tab_index: int) -> None:
        self.tab_bar.setCurrentIndex(tab_index)

    def retranslate(self) -> None:
        self.tab_bar.setTabText(RUSHES_TAB_INDEX, self.tr("Rushes"))
        self.tab_bar.setTabText(CHARACTERS_TAB_INDEX, self.tr("Characters"))
