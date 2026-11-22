"""Keep the rushes' clips linked to the script's dialogs: the automatic linking, run in the background.

It runs a moment after the script changes (typing in the editor changes it at each key) and when a rush has been
transcribed. A result computed from transcripts the user edited meanwhile is dropped and the linking runs again,
so it never undoes an edit. The user's links and kinds are kept by the linking itself (`dialog_matching.py`).
The improvisations and the talk between takes are found after it (`improvisation_detection.py`), with the text model
of the AI analysis when it is downloaded.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

from easy_saga.core.episode.rushes.dialog_matching import link_clips_to_dialogs
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, list_dialog_lines
from easy_saga.core.episode.rushes.improvisation_detection import TextsEmbedder, detect_improvisations
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.ui.common.ai_models import get_shared_text_embedder
from easy_saga.ui.common.background_task import BackgroundTask

_LINKING_DELAY_MS = 800

TranscriptsGetter = Callable[[], tuple[RushTranscript, ...]]
TranscriptSetter = Callable[[RushTranscript], None]
DialogLinesSetter = Callable[[tuple[DialogLine, ...]], None]


def link_and_mark_clips(
    transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...], embed_texts: TextsEmbedder | None
) -> tuple[RushTranscript, ...]:
    """Background task: link the clips to the dialogs, then find the improvisations and the talk."""
    return detect_improvisations(link_clips_to_dialogs(transcripts, dialog_lines), dialog_lines, embed_texts)


class DialogLinking(QObject):
    """Links the clips of one episode's rushes to its script's dialogs."""

    def __init__(
        self,
        parent: QObject,
        get_transcripts: TranscriptsGetter,
        set_transcript: TranscriptSetter,
        set_dialog_lines: DialogLinesSetter,
    ) -> None:
        super().__init__(parent)
        self._get_transcripts = get_transcripts
        self._set_transcript = set_transcript
        self._set_dialog_lines = set_dialog_lines
        self.dialog_lines: tuple[DialogLine, ...] = ()
        self._is_running = False
        self._delay_timer = QTimer(self)
        self._delay_timer.setSingleShot(True)
        self._delay_timer.setInterval(_LINKING_DELAY_MS)
        self._delay_timer.timeout.connect(self._start_linking)

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """The episode's script (as corrected by the user): its dialogs are the ones to link to."""
        dialog_lines = list_dialog_lines(analyzed_script)
        if dialog_lines == self.dialog_lines:
            return
        self.dialog_lines = dialog_lines
        self._set_dialog_lines(dialog_lines)
        self.schedule()

    def schedule(self) -> None:
        """Link again soon (the timer gathers changes made in a row)."""
        self._delay_timer.start()

    def link_now(self) -> None:
        """Link without waiting (tests, and a project just opened)."""
        self._delay_timer.stop()
        self._start_linking()

    def is_running(self) -> bool:
        return self._is_running or self._delay_timer.isActive()

    def _start_linking(self) -> None:
        transcripts = self._get_transcripts()
        if self._is_running:
            self.schedule()  # the running one may be stale: try again after it
            return
        if not self.dialog_lines or not transcripts:
            return
        self._is_running = True
        linking_task = BackgroundTask(link_and_mark_clips, transcripts, self.dialog_lines, get_shared_text_embedder())
        linking_task.signals.succeeded.connect(lambda linked: self._on_linked(transcripts, linked))
        linking_task.signals.failed.connect(self._on_failed)
        linking_task.start()

    def _on_linked(
        self, linked_from: tuple[RushTranscript, ...], linked_transcripts: tuple[RushTranscript, ...]
    ) -> None:
        self._is_running = False
        if self._get_transcripts() != linked_from:  # edited meanwhile: the result would undo the edit
            self.schedule()
            return
        for original_transcript, linked_transcript in zip(linked_from, linked_transcripts):
            if linked_transcript != original_transcript:
                self._set_transcript(linked_transcript)

    def _on_failed(self, _error_message: str) -> None:
        self._is_running = False
