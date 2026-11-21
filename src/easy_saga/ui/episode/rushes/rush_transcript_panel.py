"""The speech-to-text part of a rush's block: its state, one action button, and the transcript lines.

States: the model is needed (Download), downloading (Cancel), waiting for another rush, transcribing (Cancel),
cancelled or failed (Transcribe), done (the language and the number of lines). The tab decides; the panel shows.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.ml.model_files import SPEECH_MODEL
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.rush_transcript_view import RushTranscriptView

_BYTES_PER_MEGABYTE = 1024 * 1024

# What the action button does in each state ("" = no button).
MODEL_NEEDED, DOWNLOADING, WAITING, TRANSCRIBING, STOPPED, DONE = (
    "model_needed",
    "downloading",
    "waiting",
    "transcribing",
    "stopped",
    "done",
)


class RushTranscriptPanel(QWidget):
    """Shows where the transcript of a rush stands; its button asks the tab to act."""

    download_requested = Signal()
    transcribe_requested = Signal()
    cancel_requested = Signal()  # of the download or of the transcription

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self._percent_done = 0
        self._downloaded_bytes = (0, 0)
        self._error_message = ""
        self._transcript: RushTranscript | None = None
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        set_text_role(self.status_label, "muted")
        self.action_button = QPushButton()
        self.action_button.clicked.connect(self._on_action_clicked)
        self.transcript_view = RushTranscriptView()
        self._build_layout()
        self._show_state("")
        follow_changes(self, on_language_change=self.retranslate)

    def get_transcript(self) -> RushTranscript | None:
        return self._transcript

    def show_transcript(self, transcript: RushTranscript) -> None:
        self._transcript = transcript
        self.transcript_view.set_segments(transcript.segments)
        self._show_state(DONE)

    def show_model_needed(self, error_message: str = "") -> None:
        self._error_message = error_message
        self._show_state(MODEL_NEEDED)

    def show_downloading(self, downloaded_bytes: int, total_bytes: int) -> None:
        self._downloaded_bytes = (downloaded_bytes, total_bytes)
        self._show_state(DOWNLOADING)

    def show_waiting(self) -> None:
        self._show_state(WAITING)

    def show_transcribing(self, percent_done: int) -> None:
        if self.state != TRANSCRIBING:
            self.transcript_view.set_segments(())  # a new transcription starts from nothing
        self._percent_done = percent_done
        self._show_state(TRANSCRIBING)

    def append_segment(self, segment: SubtitleSegment) -> None:
        self.transcript_view.add_segment(segment)

    def show_stopped(self, error_message: str = "") -> None:
        """Cancelled ("") or failed: the lines found so far are dropped, Transcribe starts again."""
        self._error_message = error_message
        self.transcript_view.set_segments(self._transcript.segments if self._transcript else ())
        self._show_state(STOPPED)

    def retranslate(self) -> None:
        self.status_label.setText(self._get_status_text())
        self.action_button.setText(self._get_action_text())
        self.action_button.setVisible(bool(self.action_button.text()))

    def _show_state(self, state: str) -> None:
        self.state = state
        self.setVisible(bool(state))
        has_lines = self.transcript_view.count() > 0
        self.transcript_view.setVisible(has_lines or state == TRANSCRIBING)
        self.retranslate()

    def _get_status_text(self) -> str:
        if self.state == MODEL_NEEDED:
            needed_text = self.tr("Speech to text needs the speech model ({0} MB, downloaded once).").format(
                _get_model_megabytes()
            )
            return f"{needed_text}\n{self._error_message}" if self._error_message else needed_text
        if self.state == DOWNLOADING:
            downloaded_bytes, total_bytes = self._downloaded_bytes
            return self.tr("Downloading the speech model… {0} / {1} MB").format(
                downloaded_bytes // _BYTES_PER_MEGABYTE, total_bytes // _BYTES_PER_MEGABYTE
            )
        if self.state == WAITING:
            return self.tr("Waiting to transcribe (another rush is being transcribed)")
        if self.state == TRANSCRIBING:
            return self.tr("Transcribing… {0} %").format(self._percent_done)
        if self.state == STOPPED:
            if self._error_message:
                return self.tr("Transcription failed: {0}").format(self._error_message)
            return self.tr("Transcription cancelled")
        if self.state == DONE and self._transcript is not None:
            return self.tr("Transcript ({0}): {1} lines").format(
                self._transcript.language or "?", len(self._transcript.segments)
            )
        return ""

    def _get_action_text(self) -> str:
        if self.state == MODEL_NEEDED:
            return self.tr("Download")
        if self.state in (DOWNLOADING, WAITING, TRANSCRIBING):
            return self.tr("Cancel")
        if self.state == STOPPED:
            return self.tr("Transcribe")
        return ""

    def _on_action_clicked(self) -> None:
        if self.state == MODEL_NEEDED:
            self.download_requested.emit()
        elif self.state == STOPPED:
            self.transcribe_requested.emit()
        else:
            self.cancel_requested.emit()

    def _build_layout(self) -> None:
        status_layout = QHBoxLayout()
        status_layout.setSpacing(SPACING_S)
        status_layout.addWidget(self.status_label, stretch=1)
        status_layout.addWidget(self.action_button)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(SPACING_S)
        panel_layout.addLayout(status_layout)
        panel_layout.addWidget(self.transcript_view)


def _get_model_megabytes() -> int:
    return SPEECH_MODEL.size_bytes // _BYTES_PER_MEGABYTE
