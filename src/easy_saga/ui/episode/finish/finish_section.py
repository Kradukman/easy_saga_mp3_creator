"""The Finish feature of an episode: the finished episode's audio file (dropped once, anywhere on the feature, or
chosen), then its tabs Tags and SRT Analysis as view buttons, like Rushes."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Signal

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.project_model import Episode
from easy_saga.ui.common.docking.view_section import ViewSection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.finish.final_audio_box import FinalAudioBox
from easy_saga.ui.episode.finish.srt_page import SrtPage
from easy_saga.ui.episode.finish.tags_page import TagContext, TagsPage

TAGS_VIEW, SRT_VIEW = "tags", "srt"
_VIEW_KEYS = (TAGS_VIEW, SRT_VIEW)


class FinishSection(ViewSection):
    """The Finish feature of an episode: its audio file, then its Tags and SRT Analysis tabs."""

    changed = Signal()  # something saved with the episode changed (file, tags, transcript, subtitles, SRT path)

    def __init__(self, episode: Episode, read_tag_context: Callable[[], TagContext] = TagContext) -> None:
        super().__init__("finish", _VIEW_KEYS)
        self.audio_box = FinalAudioBox(self)
        self.tags_page = TagsPage(read_tag_context)
        self.srt_page = SrtPage()
        self._show_pages((self.tags_page, self.srt_page), widgets_above=(self.audio_box,))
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
