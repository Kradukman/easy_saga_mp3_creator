"""The Rushes feature of an episode: its tabs, Rushes (the audio files), Characters (the takes of each dialog) and
Takes (every take of a character), as the Script feature's view buttons, with their counts."""

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.docking.page_buttons import PageButtons
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.view_button_row import ViewButtonRow
from easy_saga.ui.episode.rushes.characters.rush_characters_tab import RushCharactersTab
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.takes.rush_takes_tab import RushTakesTab

RUSHES_VIEW, CHARACTERS_VIEW, TAKES_VIEW = "rushes", "characters", "takes"
RUSHES_TAB_INDEX, CHARACTERS_TAB_INDEX, TAKES_TAB_INDEX = range(3)
_VIEW_KEYS = (RUSHES_VIEW, CHARACTERS_VIEW, TAKES_VIEW)


class RushesSection(DockableArea):
    """The view buttons over the three tabs; Characters and Takes work on the Rushes tab's transcripts."""

    def __init__(
        self,
        rush_paths: tuple[str, ...],
        rush_transcripts: tuple[RushTranscript, ...],
        rush_gains: tuple[tuple[str, RushGain], ...] = (),
        selection: EpisodeSelection | None = None,
    ) -> None:
        super().__init__("rushes", has_title_bar=False)
        self.rushes_tab = RushesTab(rush_paths, rush_transcripts, rush_gains)
        self.selection = selection or EpisodeSelection(self)  # what is chosen in the episode
        self.rushes_tab.dialog_lines_changed.connect(
            lambda: self.selection.follow_dialogs(self.rushes_tab.dialog_linking.dialog_lines)
        )
        self.characters_tab = RushCharactersTab(self.rushes_tab, self.selection)
        self.takes_tab = RushTakesTab(self.rushes_tab, self.selection)
        self.view_selector = ViewButtonRow(_VIEW_KEYS)
        self.view_selector.view_selected.connect(lambda view_key: self.show_tab(_VIEW_KEYS.index(view_key)))
        self.tab_pages = AreaStack()
        self.tab_pages.addWidget(self.rushes_tab)
        self.tab_pages.addWidget(self.characters_tab)
        self.tab_pages.addWidget(self.takes_tab)
        self.tab_pages.page_needed.connect(
            lambda page: self.show_tab((self.rushes_tab, self.characters_tab, self.takes_tab).index(page))
        )
        self.page_buttons = PageButtons(self, self._find_page_of)
        for view_button in self.view_selector.view_buttons.values():
            self.page_buttons.watch(view_button)
        section_layout = QVBoxLayout(self.area_body)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(0)
        section_layout.addWidget(self.view_selector)
        section_layout.addWidget(self.tab_pages, stretch=1)
        self.rushes_tab.rushes_changed.connect(self.retranslate)
        self.rushes_tab.dialog_lines_changed.connect(self.retranslate)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_tab(self, tab_index: int) -> None:
        """Show the tab at that index (brought to the front when it is open elsewhere)."""
        pages = (self.rushes_tab, self.characters_tab, self.takes_tab)
        self.tab_pages.setCurrentWidget(pages[tab_index])
        # A page open elsewhere is brought to the front: the page shown here does not change.
        self.view_selector.select_view(_VIEW_KEYS[pages.index(self.tab_pages.currentWidget())])

    def _find_page_of(self, view_button: QWidget) -> DockableArea:
        pages = (self.rushes_tab, self.characters_tab, self.takes_tab)
        return pages[list(self.view_selector.view_buttons.values()).index(view_button)]

    def retranslate(self) -> None:
        """Button texts with their counts: the rushes, the characters who have dialogs, the clips (Takes)."""
        rush_count = len(self.rushes_tab.get_rush_paths())
        character_count = self.characters_tab.count_characters()
        self.view_selector.view_buttons[RUSHES_VIEW].setText(self.tr("Rushes ({0})").format(rush_count))
        self.view_selector.view_buttons[CHARACTERS_VIEW].setText(self.tr("Characters ({0})").format(character_count))
        take_count = sum(len(transcript.segments) for transcript in self.rushes_tab.get_rush_transcripts())
        self.view_selector.view_buttons[TAKES_VIEW].setText(self.tr("Takes ({0})").format(take_count))
