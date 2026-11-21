"""The speech-to-text part of a rush's block: its state, one action button, and the transcript lines.

States: the model is needed (a link to Tools > Speech to text…, Transcribe disabled), waiting for another rush,
transcribing (Cancel), cancelled or failed (Transcribe), done (the language and the number of lines).
The tab decides; the panel shows.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    RushTranscript,
    build_rush_transcript,
    with_added_segment,
    with_segment_text,
    without_segment,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.rush_transcript_view import RushTranscriptView

MODEL_NEEDED, WAITING, TRANSCRIBING, STOPPED, DONE = "model_needed", "waiting", "transcribing", "stopped", "done"


class RushTranscriptPanel(QWidget):
    """Shows where the transcript of a rush stands; its button asks the tab to act."""

    speech_settings_requested = Signal()  # the link to Tools > Speech to text… (to download the model)
    transcribe_requested = Signal()
    cancel_requested = Signal()
    transcript_edited = Signal()  # the user added, corrected or deleted a line (the project saves it)

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self._percent_done: int | None = None  # None: the model loads, no progress known yet
        self._error_message = ""
        self._transcript: RushTranscript | None = None
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        set_text_role(self.status_label, "muted")
        self.status_label.linkActivated.connect(lambda _link: self.speech_settings_requested.emit())
        self.action_button = QPushButton()
        self.action_button.clicked.connect(self._on_action_clicked)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)  # the status says the percentage
        self.transcript_view = RushTranscriptView()
        self.transcript_view.text_edited.connect(self.change_line_text)
        self.transcript_view.delete_requested.connect(self.delete_line)
        self._build_layout()
        self._show_state("")
        follow_changes(self, on_language_change=self.retranslate)

    def get_transcript(self) -> RushTranscript | None:
        return self._transcript

    def show_transcript(self, transcript: RushTranscript) -> None:
        self._transcript = transcript
        self.transcript_view.set_segments(transcript.segments)
        self._show_state(DONE)

    def can_add_line(self) -> bool:
        """Not while the rush is (about to be) transcribed: its new transcript would replace the line."""
        return self.state not in (WAITING, TRANSCRIBING)

    def add_line(self, start_seconds: float, end_seconds: float, rush_path: Path) -> int:
        """A hand-made line with empty text, in time order (it starts a transcript if there is none); its row."""
        transcript = self._transcript or build_rush_transcript(rush_path, "", ())
        self._transcript, row = with_added_segment(transcript, SubtitleSegment(start_seconds, end_seconds, ""))
        self.show_transcript(self._transcript)
        self.transcript_edited.emit()
        return row

    def change_line_text(self, row: int, text: str) -> None:
        if self._transcript is None or self._transcript.segments[row].text == text:
            return
        self._transcript = with_segment_text(self._transcript, row, text)
        self.transcript_edited.emit()

    def delete_line(self, row: int) -> None:
        if self._transcript is None:
            return
        self._transcript = without_segment(self._transcript, row)
        self.show_transcript(self._transcript)
        self.transcript_edited.emit()

    def show_model_needed(self) -> None:
        """The chosen speech model is not downloaded: nothing can run until it is (Transcribe is disabled)."""
        self._show_state(MODEL_NEEDED)

    def show_waiting(self) -> None:
        self._show_state(WAITING)

    def show_transcribing(self, percent_done: int | None) -> None:
        """`percent_done` None: the model loads and the first words are looked for (the bar is busy)."""
        if self.state != TRANSCRIBING:
            self.transcript_view.set_segments(())  # a new transcription starts from nothing
        self._percent_done = percent_done
        if percent_done is None:
            self.progress_bar.setRange(0, 0)  # busy: moves without a value
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(percent_done)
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
        self.action_button.setEnabled(self.state != MODEL_NEEDED)
        if self.state in (MODEL_NEEDED, STOPPED):
            self.action_button.setToolTip(
                self.tr("Transcribe the rush again: its lines, hand-made ones too, are replaced")
            )
        else:
            self.action_button.setToolTip("")

    def _show_state(self, state: str) -> None:
        self.state = state
        self.setVisible(bool(state))
        has_lines = self.transcript_view.rowCount() > 0
        self.transcript_view.setVisible(has_lines or state == TRANSCRIBING)
        self.progress_bar.setVisible(state == TRANSCRIBING)
        self.retranslate()

    def _get_status_text(self) -> str:
        if self.state == MODEL_NEEDED:
            return self.tr('Speech model not downloaded: <a href="speech">Tools ▸ Speech to text…</a>')
        if self.state == WAITING:
            return self.tr("Waiting to transcribe (another rush is being transcribed)")
        if self.state == TRANSCRIBING and self._percent_done is None:
            return self.tr("Loading the speech model…")
        if self.state == TRANSCRIBING:
            return self.tr("Transcribing… {0} %").format(self._percent_done)
        if self.state == STOPPED:
            if self._error_message:
                return self.tr("Transcription failed: {0}").format(self._error_message)
            return self.tr("Transcription cancelled")
        if self.state == DONE and self._transcript is not None:
            line_count = len(self._transcript.segments)
            if not self._transcript.language:  # only hand-made lines
                return self.tr("Transcript: {0} lines").format(line_count)
            return self.tr("Transcript ({0}): {1} lines").format(self._transcript.language, line_count)
        return ""

    def _get_action_text(self) -> str:
        if self.state in (WAITING, TRANSCRIBING):
            return self.tr("Cancel")
        if self.state in (MODEL_NEEDED, STOPPED):
            return self.tr("Transcribe")
        return ""

    def _on_action_clicked(self) -> None:
        if self.state == STOPPED:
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
        panel_layout.addWidget(self.progress_bar)
        panel_layout.addWidget(self.transcript_view)
