"""The transcripts of a Rushes tab: which rush needs one, and the shared queue and model download, to its block.

A loaded rush with no transcript, or one made from another version of its file, waits for the user's Analyse (or
is transcribed at once when "Analyse new rushes automatically" is on). Without the speech model, it waits for it
(downloaded from Tools > Rush analysis…; `start_waiting_rushes` once it is ready). Saved transcripts are shown as
they are, never made again. A rush the user asked to analyse has its voices found after its transcription.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, is_transcript_current
from easy_saga.ui.episode.rushes.rush_block import RushBlock
from easy_saga.ui.common.ai_models import is_automatic_analysis_enabled
from easy_saga.ui.episode.rushes.rush_transcript_panel import MODEL_NEEDED
from easy_saga.ui.episode.rushes.rush_transcription import get_rush_transcription
from easy_saga.ui.common.speech_model_download import get_speech_model_download

BlockFinder = Callable[[Path], RushBlock | None]
BlockLister = Callable[[], list[RushBlock]]


class RushesTranscripts(QObject):
    """Starts, follows and keeps the transcripts of one tab's rushes."""

    transcripts_changed = Signal()  # a transcript was made or dropped (the project saves them)
    speech_settings_requested = Signal()  # a rush's link to Tools > Rush analysis…
    # (Path, asked by the user): the rush was transcribed (its clips are linked, its voices found if asked or automatic)
    transcript_finished = Signal(object, bool)

    def __init__(
        self, parent: QObject, find_block: BlockFinder, list_blocks: BlockLister, saved: tuple[RushTranscript, ...]
    ) -> None:
        super().__init__(parent)
        self._find_block = find_block
        self._list_blocks = list_blocks
        self._saved_by_path = {transcript.rush_path: transcript for transcript in saved}
        self._transcription = get_rush_transcription()
        self._model_download = get_speech_model_download()
        self._paths_asked_by_user: set[Path] = set()  # Analyse clicked: the voices follow the transcription
        self._connect_transcription()

    def get_transcripts(self, are_blocks_created: bool) -> tuple[RushTranscript, ...]:
        """What the project saves: the blocks' transcripts (the saved ones until the blocks exist)."""
        if not are_blocks_created:
            return tuple(self._saved_by_path.values())
        block_transcripts = (block.transcript_panel.get_transcript() for block in self._list_blocks())
        return tuple(transcript for transcript in block_transcripts if transcript is not None)

    def follow_block(self, block: RushBlock) -> None:
        """A new block: its buttons act on its rush; a saved transcript is shown at once."""
        panel = block.transcript_panel
        panel.speech_settings_requested.connect(self.speech_settings_requested)
        panel.transcribe_requested.connect(partial(self._start_asked_transcript, block))
        panel.cancel_requested.connect(partial(self._cancel, block))
        panel.transcript_edited.connect(self.transcripts_changed)
        saved_transcript = self._saved_by_path.pop(str(block.rush_path), None)
        if saved_transcript is not None:
            panel.show_transcript(saved_transcript)

    def on_rush_loaded(self, block: RushBlock) -> None:
        """The rush can be played: transcribe it unless its transcript matches its file."""
        transcript = block.transcript_panel.get_transcript()
        if transcript is not None and is_transcript_current(transcript):
            return
        if is_automatic_analysis_enabled():
            self._start_transcript(block)
        else:
            block.transcript_panel.show_not_started()

    def start_waiting_rushes(self) -> None:
        """The speech model is ready: transcribe the rushes that waited for it (not those never asked for)."""
        for block in self._list_blocks():
            if block.transcript_panel.state == MODEL_NEEDED:
                self._start_transcript(block)

    def forget_block(self, block: RushBlock) -> None:
        """The rush was removed: stop its transcription (its transcript goes with it)."""
        self._transcription.cancel(block.rush_path)
        if block.transcript_panel.get_transcript() is not None:
            self.transcripts_changed.emit()

    def _start_asked_transcript(self, block: RushBlock) -> None:
        """Analyse clicked on a rush: its transcription, then its voices."""
        self._paths_asked_by_user.add(block.rush_path)
        self._start_transcript(block)

    def _start_transcript(self, block: RushBlock) -> None:
        if self._model_download.is_chosen_model_ready():
            self._transcription.request(block.rush_path)
        else:
            block.transcript_panel.show_model_needed()

    def _cancel(self, block: RushBlock) -> None:
        self._transcription.cancel(block.rush_path)

    # ----- The shared queue, to the block of the rush --------------------------------

    def _connect_transcription(self) -> None:
        transcription = self._transcription
        transcription.waiting.connect(self._on_waiting)
        transcription.started.connect(self._on_started)
        transcription.segment_found.connect(self._on_segment_found)
        transcription.progressed.connect(self._on_progressed)
        transcription.finished.connect(self._on_finished)
        transcription.failed.connect(self._on_failed)
        transcription.cancelled.connect(self._on_cancelled)

    def _on_waiting(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_waiting()

    def _on_started(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_transcribing(None)  # the model loads first

    def _on_segment_found(self, rush_path: Path, segment: SubtitleSegment) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.append_segment(segment)

    def _on_progressed(self, rush_path: Path, percent_done: int) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_transcribing(percent_done)

    def _on_finished(self, rush_path: Path, transcript: RushTranscript) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_transcript(transcript)
            self.transcripts_changed.emit()
            is_asked_by_user = rush_path in self._paths_asked_by_user
            self._paths_asked_by_user.discard(rush_path)
            self.transcript_finished.emit(rush_path, is_asked_by_user)

    def _on_failed(self, rush_path: Path, error_message: str) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_stopped(error_message)

    def _on_cancelled(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_stopped()
