"""Keep the rushes' clips linked to the script's dialogs: the automatic linking, run in the background.

It runs a moment after the script changes (typing in the editor changes it at each key) and when a rush has been
transcribed. A result computed from transcripts the user edited meanwhile is dropped and the linking runs again,
so it never undoes an edit. The user's links and kinds are kept by the linking itself (`dialog_matching.py`).
The improvisations and the talk between takes are found after it (`improvisation_detection.py`), with the text model
of the AI analysis when it is downloaded. The project's characters give the casting (who plays each speaker): a voice
never takes the dialogs of a character played by another actor.

The linking's inputs are signed after each run (`linking_signature.py`), and the signature is saved with the
episode: at the next opening, the same signature means the saved links are already its answer, and it is not run.

The linking itself is pure Python and long (seconds on a big episode): run in a thread, it would hold Python's
lock and the window would freeze in between; it runs in a separate process instead (`_get_linking_process`).
"""

import multiprocessing
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from PySide6.QtCore import QObject, QTimer, Signal

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.rushes.linking_process import link_clips_with
from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings, link_clips_to_dialogs
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, list_dialog_lines
from easy_saga.core.episode.rushes.improvisation_detection import TextsEmbedder, detect_improvisations
from easy_saga.core.episode.rushes.linking_signature import compute_linking_signature
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.project_characters import map_actor_ids_by_speaker
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.ui.common.ai_models import get_matching_settings, get_shared_text_embedder
from easy_saga.ui.common.background_task import BackgroundTask

_LINKING_DELAY_MS = 800

TranscriptsGetter = Callable[[], tuple[RushTranscript, ...]]
TranscriptSetter = Callable[[RushTranscript], None]
DialogLinesSetter = Callable[[tuple[DialogLine, ...]], None]

_linking_process: ProcessPoolExecutor | None = None  # started at the first linking, kept for the next ones


def link_and_mark_clips(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    actor_ids_by_speaker: dict[str, str],
    embed_texts: TextsEmbedder | None,
    matching_settings: MatchingSettings,
) -> tuple[RushTranscript, ...]:
    """Background task: link the clips to the dialogs (in the linking process), then find the improvisations and the
    talk (here: the text model is loaded in this process, and runs outside Python's lock)."""
    linking_arguments = (transcripts, dialog_lines, actor_ids_by_speaker, matching_settings)
    try:
        linking = _get_linking_process().submit(link_clips_with, get_configuration(), *linking_arguments)
        linked_transcripts = linking.result()
    except BrokenProcessPool:  # the process died (killed, out of memory): link here this time, a new one next time
        _forget_linking_process()
        linked_transcripts = link_clips_to_dialogs(*linking_arguments)
    return detect_improvisations(linked_transcripts, dialog_lines, embed_texts)


def _get_linking_process() -> ProcessPoolExecutor:
    global _linking_process
    if _linking_process is None:
        # "spawn": a fresh Python that imports only what the linking needs (forking a Qt app is unsafe).
        _linking_process = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"))
    return _linking_process


def _forget_linking_process() -> None:
    global _linking_process
    if _linking_process is not None:
        _linking_process.shutdown(wait=False, cancel_futures=True)
    _linking_process = None


class DialogLinking(QObject):
    """Links the clips of one episode's rushes to its script's dialogs."""

    linking_finished = Signal()  # nothing left to link (a run ended, or there was nothing to link)
    signature_changed = Signal()  # a new linking signature: the project saves it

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
        self._project_characters: tuple[ProjectCharacter, ...] = ()
        self._actor_ids_by_speaker: dict[str, str] = {}
        self._is_running = False
        self.saved_signature = ""  # what the saved links were computed from ("": never linked)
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
        self._update_casting()
        self.schedule()

    def set_project_characters(self, project_characters: tuple[ProjectCharacter, ...]) -> None:
        """The project's characters: who plays whom. A change of casting links again."""
        self._project_characters = project_characters
        if self._update_casting():
            self.schedule()

    def get_casting(self) -> dict[str, str]:
        """The actor of each speaker of the script ("" when not cast)."""
        return dict(self._actor_ids_by_speaker)

    def _update_casting(self) -> bool:
        """The actor of each speaker of the script; True when it changed."""
        speakers = dict.fromkeys(dialog_line.speaker for dialog_line in self.dialog_lines)
        actor_ids_by_speaker = map_actor_ids_by_speaker(self._project_characters, speakers)
        is_changed = actor_ids_by_speaker != self._actor_ids_by_speaker
        self._actor_ids_by_speaker = actor_ids_by_speaker
        return is_changed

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
            self.linking_finished.emit()
            return
        text_embedder, matching_settings = get_shared_text_embedder(), get_matching_settings()
        if self._sign(transcripts, text_embedder, matching_settings) == self.saved_signature:
            self.linking_finished.emit()  # the saved links are already the answer: nothing to compute
            return
        self._is_running = True
        linking_task = BackgroundTask(
            link_and_mark_clips,
            transcripts,
            self.dialog_lines,
            dict(self._actor_ids_by_speaker),
            text_embedder,
            matching_settings,
        )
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
        new_signature = self._sign(self._get_transcripts(), get_shared_text_embedder(), get_matching_settings())
        if new_signature != self.saved_signature:
            self.saved_signature = new_signature
            self.signature_changed.emit()
        if not self.is_running():
            self.linking_finished.emit()

    def _sign(
        self,
        transcripts: tuple[RushTranscript, ...],
        text_embedder: TextsEmbedder | None,
        matching_settings: MatchingSettings,
    ) -> str:
        return compute_linking_signature(
            transcripts, self.dialog_lines, self._actor_ids_by_speaker, matching_settings, text_embedder is not None
        )

    def _on_failed(self, _error_message: str) -> None:
        self._is_running = False
        if not self.is_running():
            self.linking_finished.emit()
