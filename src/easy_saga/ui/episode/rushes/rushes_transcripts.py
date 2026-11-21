"""The transcripts of a Rushes tab: which rush needs one, and the shared queue and model download, to its block.

A loaded rush with no transcript, or one made from another version of its file, is transcribed (or waits for the
speech model, downloaded only when the user asks). Saved transcripts are shown as they are, never made again.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, is_transcript_current
from easy_saga.ui.episode.rushes.rush_block import RushBlock
from easy_saga.ui.episode.rushes.rush_transcript_panel import DOWNLOADING, MODEL_NEEDED
from easy_saga.ui.episode.rushes.rush_transcription import get_rush_transcription
from easy_saga.ui.episode.rushes.speech_model_download import get_speech_model_download

BlockFinder = Callable[[Path], RushBlock | None]
BlockLister = Callable[[], list[RushBlock]]


class RushesTranscripts(QObject):
    """Starts, follows and keeps the transcripts of one tab's rushes."""

    transcripts_changed = Signal()  # a transcript was made or dropped (the project saves them)

    def __init__(
        self, parent: QObject, find_block: BlockFinder, list_blocks: BlockLister, saved: tuple[RushTranscript, ...]
    ) -> None:
        super().__init__(parent)
        self._find_block = find_block
        self._list_blocks = list_blocks
        self._saved_by_path = {transcript.rush_path: transcript for transcript in saved}
        self._transcription = get_rush_transcription()
        self._model_download = get_speech_model_download()
        self._connect_transcription()
        self._connect_model_download()

    def get_transcripts(self, are_blocks_created: bool) -> tuple[RushTranscript, ...]:
        """What the project saves: the blocks' transcripts (the saved ones until the blocks exist)."""
        if not are_blocks_created:
            return tuple(self._saved_by_path.values())
        block_transcripts = (block.transcript_panel.get_transcript() for block in self._list_blocks())
        return tuple(transcript for transcript in block_transcripts if transcript is not None)

    def follow_block(self, block: RushBlock) -> None:
        """A new block: its buttons act on its rush; a saved transcript is shown at once."""
        panel = block.transcript_panel
        panel.download_requested.connect(self._model_download.start)
        panel.transcribe_requested.connect(partial(self._start_transcript, block))
        panel.cancel_requested.connect(partial(self._cancel, block))
        saved_transcript = self._saved_by_path.pop(str(block.rush_path), None)
        if saved_transcript is not None:
            panel.show_transcript(saved_transcript)

    def on_rush_loaded(self, block: RushBlock) -> None:
        """The rush can be played: transcribe it unless its transcript matches its file."""
        transcript = block.transcript_panel.get_transcript()
        if transcript is not None and is_transcript_current(transcript):
            return
        self._start_transcript(block)

    def forget_block(self, block: RushBlock) -> None:
        """The rush was removed: stop its transcription (its transcript goes with it)."""
        self._transcription.cancel(block.rush_path)
        if block.transcript_panel.get_transcript() is not None:
            self.transcripts_changed.emit()

    def _start_transcript(self, block: RushBlock) -> None:
        if self._model_download.is_ready():
            self._transcription.request(block.rush_path)
        elif self._model_download.is_downloading():
            block.transcript_panel.show_downloading(0, self._model_download.get_size_bytes())
        else:
            block.transcript_panel.show_model_needed()

    def _cancel(self, block: RushBlock) -> None:
        if block.transcript_panel.state == DOWNLOADING:
            self._model_download.cancel()
        else:
            self._transcription.cancel(block.rush_path)

    def _list_blocks_waiting_for_the_model(self) -> list[RushBlock]:
        return [block for block in self._list_blocks() if block.transcript_panel.state in (MODEL_NEEDED, DOWNLOADING)]

    # ----- The shared queue and download, to the block of the rush -------------------

    def _connect_transcription(self) -> None:
        transcription = self._transcription
        transcription.waiting.connect(self._on_waiting)
        transcription.started.connect(self._on_started)
        transcription.segment_found.connect(self._on_segment_found)
        transcription.progressed.connect(self._on_progressed)
        transcription.finished.connect(self._on_finished)
        transcription.failed.connect(self._on_failed)
        transcription.cancelled.connect(self._on_cancelled)

    def _connect_model_download(self) -> None:
        self._model_download.progressed.connect(self._on_model_download_progressed)
        self._model_download.finished.connect(self._on_model_ready)
        self._model_download.failed.connect(self._on_model_download_failed)

    def _on_waiting(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_waiting()

    def _on_started(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_transcribing(0)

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

    def _on_failed(self, rush_path: Path, error_message: str) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_stopped(error_message)

    def _on_cancelled(self, rush_path: Path) -> None:
        if (block := self._find_block(rush_path)) is not None:
            block.transcript_panel.show_stopped()

    def _on_model_download_progressed(self, downloaded_bytes: int, total_bytes: int) -> None:
        for block in self._list_blocks_waiting_for_the_model():
            block.transcript_panel.show_downloading(downloaded_bytes, total_bytes)

    def _on_model_ready(self) -> None:
        for block in self._list_blocks_waiting_for_the_model():
            self._transcription.request(block.rush_path)

    def _on_model_download_failed(self, error_message: str) -> None:
        for block in self._list_blocks_waiting_for_the_model():
            block.transcript_panel.show_model_needed(error_message)
