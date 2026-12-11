"""The Finish feature of an episode: the finished episode's audio file (dropped once, anywhere on the feature, or
chosen), then its tabs Tags and SRT Analysis as view buttons, like Rushes."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.project_model import Episode
from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.docking.page_buttons import PageButtons
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.view_button_row import ViewButtonRow
from easy_saga.ui.episode.finish.final_audio_box import FinalAudioBox
from easy_saga.ui.episode.finish.srt_page import SrtPage
from easy_saga.ui.episode.finish.tags_page import TagContext, TagsPage

TAGS_VIEW, SRT_VIEW = "tags", "srt"
_VIEW_KEYS = (TAGS_VIEW, SRT_VIEW)


class FinishSection(DockableArea):
    """The Finish feature of an episode: its audio file, then its Tags and SRT Analysis tabs."""

    changed = Signal()  # something saved with the episode changed (file, tags, transcript, subtitles, SRT path)

    def __init__(self, episode: Episode, read_tag_context: Callable[[], TagContext] = TagContext) -> None:
        super().__init__("finish", has_title_bar=False)
        self.audio_box = FinalAudioBox(self)
        self.tags_page = TagsPage(read_tag_context)
        self.srt_page = SrtPage()
        self.view_selector = ViewButtonRow(_VIEW_KEYS)
        self.view_selector.view_selected.connect(lambda view_key: self.show_tab(_VIEW_KEYS.index(view_key)))
        self.tab_pages = AreaStack()
        for page in self._list_pages():
            self.tab_pages.addWidget(page)
        self.tab_pages.page_needed.connect(lambda page: self.show_tab(self._list_pages().index(page)))
        self.page_buttons = PageButtons(self, self._find_page_of)
        for view_button in self.view_selector.view_buttons.values():
            self.page_buttons.watch(view_button)
        section_layout = QVBoxLayout(self.area_body)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(0)
        section_layout.addWidget(self.view_selector)
        section_layout.addWidget(self.audio_box)
        section_layout.addWidget(self.tab_pages, stretch=1)
        self._show_episode(episode)
        self._connect_changes()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """Give the episode's analysed script to the subtitles."""
        self.srt_page.set_script(analyzed_script)

    def save_into(self, episode: Episode) -> Episode:
        """`episode` with what Finish saves."""
        audio_path = self.audio_box.audio_path
        return replace(
            episode,
            final_audio_path=str(audio_path) if audio_path else "",
            final_transcript=self.srt_page.transcript,
            final_subtitles=self.srt_page.subtitles,
            final_tags=self.tags_page.get_tags(),
            final_srt_path=self.srt_page.srt_path,
            final_voices=self.srt_page.voices,
        )

    def show_tab(self, tab_index: int) -> None:
        """Show the tab at that index (brought to the front when it is open elsewhere)."""
        pages = self._list_pages()
        self.tab_pages.setCurrentWidget(pages[tab_index])
        self.view_selector.select_view(_VIEW_KEYS[pages.index(self.tab_pages.currentWidget())])

    def retranslate(self) -> None:
        self.view_selector.view_buttons[TAGS_VIEW].setText(self.tr("Tags"))
        self.view_selector.view_buttons[SRT_VIEW].setText(self.tr("SRT Analysis"))

    def _show_episode(self, episode: Episode) -> None:
        audio_path = Path(episode.final_audio_path) if episode.final_audio_path else None
        self.audio_box.show_audio_path(audio_path)
        self.tags_page.set_tags(episode.final_tags)
        self.tags_page.set_audio_path(audio_path)
        self.srt_page.show_saved(
            episode.final_transcript, episode.final_subtitles, episode.final_srt_path, episode.final_voices
        )
        self.srt_page.set_audio_path(audio_path)

    def _connect_changes(self) -> None:
        self.audio_box.audio_chosen.connect(self._on_audio_chosen)
        for change_signal in (
            self.tags_page.tags_changed,
            self.srt_page.transcript_changed,
            self.srt_page.voices_changed,
            self.srt_page.subtitles_changed,
            self.srt_page.srt_path_changed,
        ):
            change_signal.connect(lambda *_change: self.changed.emit())

    def _on_audio_chosen(self, audio_path: Path) -> None:
        self.tags_page.set_audio_path(audio_path)
        self.srt_page.set_audio_path(audio_path)
        self.changed.emit()

    def _list_pages(self) -> tuple[DockableArea, ...]:
        return (self.tags_page, self.srt_page)

    def _find_page_of(self, view_button: QWidget) -> DockableArea:
        return self._list_pages()[list(self.view_selector.view_buttons.values()).index(view_button)]
