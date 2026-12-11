"""The voices of a Rushes tab's rushes: when to look for them, and the shared queue, to each rush's block.

A rush's voices are looked for right after it is transcribed (when the user clicked Analyse, or the analysis of new
rushes is automatic), or when the user clicks Find the voices (for rushes transcribed before). Without the voice
model, the block links to Tools > Rush analysis… and `start_waiting_rushes` starts them once it is downloaded. The
voices found are put in the transcript (the linking runs again); the user then decides, per rush, which voices are
outtakes.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.ui.common.ai_models import is_automatic_analysis_enabled, is_voice_model_downloaded
from easy_saga.ui.episode.rushes.rush_block import RushBlock
from easy_saga.ui.episode.rushes.rush_voices import Segments, get_rush_voices
from easy_saga.ui.episode.rushes.rush_voices_panel import MODEL_NEEDED

BlockFinder = Callable[[Path], RushBlock | None]
BlockLister = Callable[[], list[RushBlock]]


class RushesVoices(QObject):
    """Starts and follows the search of one tab's rushes' voices."""

    settings_requested = Signal()  # a rush's link to Tools > Rush analysis…

    def __init__(self, parent: QObject, find_block: BlockFinder, list_blocks: BlockLister) -> None:
        super().__init__(parent)
        self._find_block = find_block
        self._list_blocks = list_blocks
        self._voices = get_rush_voices()
        self._voices.waiting.connect(self._on_waiting)
        self._voices.progressed.connect(self._on_progressed)
        self._voices.finished.connect(self._on_finished)
        self._voices.failed.connect(self._on_failed)
        self._voices.cancelled.connect(self._on_cancelled)

    def follow_block(self, block: RushBlock) -> None:
        """Find the voices of that rush's block when it asks, cancel when it asks."""
        panel = block.voices_panel
        panel.find_requested.connect(partial(self._start, block))
        panel.cancel_requested.connect(partial(self._voices.cancel, block.rush_path))
        panel.settings_requested.connect(self.settings_requested)

    def on_transcribed(self, rush_path: Path, is_asked_by_user: bool) -> None:
        """A rush was just transcribed: its voices are looked for, when the user asked for its analysis or the
        analysis of new rushes is automatic."""
        is_wanted = is_asked_by_user or is_automatic_analysis_enabled()
        if is_wanted and (block := self._find_block(rush_path)) is not None:
            self._start(block)

    def start_waiting_rushes(self) -> None:
        """The voice model is ready: look for the voices of the rushes that waited for it."""
        for block in self._list_blocks():
            if block.voices_panel.state == MODEL_NEEDED:
                self._start(block)

    def forget_block(self, block: RushBlock) -> None:
        """Cancel the voices of a block that is removed."""
        self._voices.cancel(block.rush_path)

    def _start(self, block: RushBlock) -> None:
        transcript = block.transcript_panel.get_shown_transcript()
        if transcript is None or not transcript.segments:
            return
        if is_voice_model_downloaded():
            self._voices.request(block.rush_path, transcript.segments)
        else:
            block.voices_panel.show_model_needed()

    def _on_waiting(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.voices_panel.show_waiting()

    def _on_progressed(self, rush_path: Path, percent_done: int) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.voices_panel.show_finding(percent_done)

    def _on_finished(self, rush_path: Path, segments: Segments, voices: tuple[int, ...]) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.voices_panel.end_search()
            block.transcript_panel.set_found_voices(segments, voices)

    def _on_failed(self, rush_path: Path, error_message: str) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.voices_panel.show_stopped(error_message)

    def _on_cancelled(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.voices_panel.show_stopped()
