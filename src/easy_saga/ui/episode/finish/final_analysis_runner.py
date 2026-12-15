"""Runs the finished episode's analysis in the background: its speech to text, then its subtitles.

1. Speech to text through the app's queue (`speech_transcription.py`: one Whisper job at a time, whatever the
   feature), without the voice filter (a finished episode's voices over music are kept); skipped when the saved
   transcript is of this file as it is now.
2. Who speaks each line: its voice signature (the Rushes' voice model, Tools ▸ Rush analysis…), on a worker thread;
   the saved ones reused while they are of these lines and this model; without the model, the analysis goes on
   without voices.
3. The subtitles (`core/.../final_analysis.py`) on a worker thread: the dialogs linked (in the app's Python process,
   `background_process.py`: pure Python, seconds long), the sounds placed (listened for with CLAP when the sound models
   are downloaded, Tools ▸ Sound analysis…; else heard or guessed only).

Each step says where it is (`state_changed`, `progressed`); the results come as `transcript_ready`, `voices_ready` and
`subtitles_ready`. Stop cancels the speech to text; a result asked for another file or after a stop is dropped.
"""

from collections.abc import Callable
from enum import Enum
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.final_analysis import (
    TextEmbedderMaker,
    align_transcript_with,
    analyze_final_episode,
)
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.episode.finish.heard_voices import HeardVoices, build_heard_voices
from easy_saga.core.episode.finish.sound_listening import ClapSoundScorer
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, is_transcript_current
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.ml.voice_embedder import VoiceEmbedder
from easy_saga.ui.common.ai_models import (
    get_chosen_voice_model,
    get_shared_voice_embedder,
    get_text_embedder_maker,
    is_speech_model_downloaded,
    is_voice_model_downloaded,
)
from easy_saga.ui.common.background_process import run_in_python_process
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals
from easy_saga.ui.common.sound_analysis_settings import get_user_glossary
from easy_saga.ui.common.sound_models import SoundModels, are_sound_models_downloaded, get_shared_sound_models
from easy_saga.ui.common.speech_transcription import TranscriptionOptions, get_speech_transcription


class AnalysisState(Enum):
    """Where the finished episode's analysis is: its step, or why it cannot run."""

    IDLE = "idle"
    NO_SPEECH_MODEL = "no_speech_model"  # the speech-to-text model is not downloaded
    WAITING = "waiting"  # another file is being transcribed
    TRANSCRIBING = "transcribing"
    VOICES = "voices"  # finding who speaks each line
    ANALYSING = "analysing"  # linking the script and listening for the sounds
    DONE = "done"
    STOPPED = "stopped"
    FAILED = "failed"


class FinalAnalysisRunner(QObject):
    """Runs the finished episode's analysis in the background: speech to text, voices, then subtitles."""

    state_changed = Signal(object)  # AnalysisState
    progressed = Signal(int)  # percent of the current step
    transcript_ready = Signal(object)  # RushTranscript
    voices_ready = Signal(object)  # HeardVoices
    subtitles_ready = Signal(object)  # FinalSubtitles
    failed = Signal(str)  # error message

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.state = AnalysisState.IDLE
        self._audio_path: Path | None = None
        self._script: AnalyzedScript | None = None
        self._previous_subtitles = FinalSubtitles()
        self._voices: HeardVoices | None = None
        self._casting: dict[str, str] = {}
        self._run_number = 0  # a result of an older run is dropped
        self._voice_progress_signals = ProgressSignals(self)
        self._voice_progress_signals.progress_changed.connect(self._on_voices_progressed)
        self._progress_signals = ProgressSignals(self)
        self._progress_signals.progress_changed.connect(self._on_sounds_progressed)
        transcription = get_speech_transcription()
        transcription.started.connect(self._on_transcription_started)
        transcription.progressed.connect(self._on_transcription_progressed)
        transcription.finished.connect(self._on_transcribed)
        transcription.waiting.connect(self._on_transcription_waiting)
        transcription.failed.connect(self._on_transcription_failed)

    def start(
        self,
        audio_path: Path,
        analyzed_script: AnalyzedScript,
        transcript: RushTranscript | None,
        previous_subtitles: FinalSubtitles,
        voices: HeardVoices | None = None,
        actor_ids_by_speaker: dict[str, str] | None = None,
    ) -> None:
        """Analyse `audio_path` with the script; `transcript` and `voices`: the saved ones (reused when they are of
        this file as it is now); the user's edits and checks of `previous_subtitles` are kept; `actor_ids_by_speaker`:
        the casting (the voice never tells one actor's characters apart)."""
        self._run_number += 1
        self._audio_path, self._script, self._previous_subtitles = audio_path, analyzed_script, previous_subtitles
        self._voices, self._casting = voices, actor_ids_by_speaker or {}
        if transcript is not None and Path(transcript.rush_path) == audio_path and is_transcript_current(transcript):
            self._find_voices(transcript)
            return
        if not is_speech_model_downloaded():
            self._set_state(AnalysisState.NO_SPEECH_MODEL)
            return
        self._set_state(AnalysisState.TRANSCRIBING)
        get_speech_transcription().request(audio_path, TranscriptionOptions(is_voice_filtered=False))

    def stop(self) -> None:
        """The speech to text stops (it starts again from the beginning); a running analysis's result is dropped."""
        self._run_number += 1
        if self._audio_path is not None:
            get_speech_transcription().cancel(self._audio_path)
        self._set_state(AnalysisState.STOPPED)

    def is_running(self) -> bool:
        """True while a step runs or waits its turn."""
        running_states = (
            AnalysisState.WAITING,
            AnalysisState.TRANSCRIBING,
            AnalysisState.VOICES,
            AnalysisState.ANALYSING,
        )
        return self.state in running_states

    def _find_voices(self, transcript: RushTranscript) -> None:
        """The lines' voices (saved ones still right, or computed), then the analysis; none without the model."""
        model_key = get_chosen_voice_model().key
        if not is_voice_model_downloaded():
            self._voices = None
            self._analyse(transcript)
            return
        if self._voices is not None and self._voices.is_for(transcript.segments, model_key):
            self._analyse(transcript)
            return
        self._set_state(AnalysisState.VOICES)
        run_number = self._run_number
        task = BackgroundTask(
            _compute_voices,
            get_shared_voice_embedder(),
            transcript,
            model_key,
            self._voice_progress_signals,
            lambda: run_number != self._run_number,
        )
        task.deliver_to(
            self,
            lambda voices: self._on_voices_found(run_number, transcript, voices),
            lambda _error: self._on_voices_found(run_number, transcript, None),
        )
        task.start()

    def _on_voices_found(self, run_number: int, transcript: RushTranscript, voices: HeardVoices | None) -> None:
        """Found (saved with the episode), or failed: the analysis goes on without them."""
        if run_number != self._run_number:
            return
        self._voices = voices
        if voices is not None:
            self.voices_ready.emit(voices)
        self._analyse(transcript)

    def _on_voices_progressed(self, done_count: int, total_count: int) -> None:
        if self.state is AnalysisState.VOICES and total_count:
            self.progressed.emit(round(100 * done_count / total_count))

    def _analyse(self, transcript: RushTranscript) -> None:
        self._set_state(AnalysisState.ANALYSING)
        sound_models = get_shared_sound_models() if are_sound_models_downloaded() else None
        task = BackgroundTask(
            _run_analysis,
            transcript,
            self._script,
            sound_models,
            get_user_glossary(),
            self._previous_subtitles,
            self._progress_signals,
            self._voices,
            self._casting,
            get_text_embedder_maker(),
        )
        run_number = self._run_number
        task.deliver_to(
            self,
            lambda subtitles: self._on_analysed(run_number, subtitles),
            lambda error_message: self._on_analysis_failed(run_number, error_message),
        )
        task.start()

    def _on_analysed(self, run_number: int, subtitles: FinalSubtitles) -> None:
        if run_number == self._run_number:
            self._set_state(AnalysisState.DONE)
            self.subtitles_ready.emit(subtitles)

    def _on_analysis_failed(self, run_number: int, error_message: str) -> None:
        if run_number == self._run_number:
            self._set_state(AnalysisState.FAILED)
            self.failed.emit(error_message)

    def _on_sounds_progressed(self, done_count: int, total_count: int) -> None:
        if self.state is AnalysisState.ANALYSING and total_count:
            self.progressed.emit(round(100 * done_count / total_count))

    def _on_transcription_started(self, audio_path: Path) -> None:
        if audio_path == self._audio_path and self.state is AnalysisState.WAITING:
            self._set_state(AnalysisState.TRANSCRIBING)

    def _on_transcription_waiting(self, audio_path: Path) -> None:
        if audio_path == self._audio_path:
            self._set_state(AnalysisState.WAITING)

    def _on_transcription_progressed(self, audio_path: Path, percent_done: int) -> None:
        if audio_path == self._audio_path and self.state is AnalysisState.TRANSCRIBING:
            self.progressed.emit(percent_done)

    def _on_transcribed(self, audio_path: Path, transcript: RushTranscript) -> None:
        if audio_path != self._audio_path or self.state is not AnalysisState.TRANSCRIBING:
            return
        self.transcript_ready.emit(transcript)
        self._find_voices(transcript)

    def _on_transcription_failed(self, audio_path: Path, error_message: str) -> None:
        if audio_path == self._audio_path and self.is_running():
            self._set_state(AnalysisState.FAILED)
            self.failed.emit(error_message)

    def _set_state(self, state: AnalysisState) -> None:
        self.state = state
        self.state_changed.emit(state)


def _compute_voices(
    embedder: VoiceEmbedder,
    transcript: RushTranscript,
    model_key: str,
    progress_signals: ProgressSignals,
    is_cancelled: Callable[[], bool],
) -> HeardVoices:
    """Run on a worker thread: the voice signature of each heard line."""
    clip_times = [(segment.start_seconds, segment.end_seconds) for segment in transcript.segments]
    signatures = embedder.compute_signatures(
        Path(transcript.rush_path),
        clip_times,
        lambda percent_done: progress_signals.progress_changed.emit(percent_done, 100),
        is_cancelled,
    )
    return build_heard_voices(signatures, transcript.segments, model_key)


def _run_analysis(
    transcript: RushTranscript,
    analyzed_script: AnalyzedScript,
    sound_models: SoundModels | None,
    user_glossary: dict[str, str],
    previous_subtitles: FinalSubtitles,
    progress_signals: ProgressSignals,
    voices: HeardVoices | None,
    actor_ids_by_speaker: dict[str, str],
    make_text_embedder: TextEmbedderMaker | None,
) -> FinalSubtitles:
    """Run on a worker thread: only emits signals."""
    scorer = None
    if sound_models is not None:
        placement_rules = get_configuration().finish.placement
        audio_path = Path(transcript.rush_path)
        scorer = ClapSoundScorer(
            audio_path, sound_models.clap_model, sound_models.word_embedder, user_glossary, placement_rules
        )
    subtitles = analyze_final_episode(
        transcript,
        analyzed_script,
        scorer,
        previous_subtitles,
        progress_signals.progress_changed.emit,
        partial(run_in_python_process, align_transcript_with),
        voices,
        actor_ids_by_speaker,
        make_text_embedder,
    )
    if sound_models is not None:
        sound_models.word_cache.save()  # the words' vectors found this time
    return subtitles
