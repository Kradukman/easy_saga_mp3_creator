"""The microphone heard as phrases and transcribed live, shared by every dictation (the script's, a cue recorded).

The microphone (`microphone_capture.py`) is cut into pieces and phrases (`ml/phrase_detection.py`); each is
transcribed in the background by the speech model the rushes use (`ai_models`, one model in memory), one at a time,
in the order said:
- a piece gives the phrase's words so far (`piece_heard`), so they are written while the speaker talks;
- at the pause the whole phrase is heard again (`phrase_heard`): better words at the pieces' cuts. Its pieces still
  waiting are dropped; pieces waiting together are heard as one (a slow computer catches up).
`stop` finishes what was said (the phrase being said ends there), even when listening starts again meanwhile (the next
line dictated); `cancel` drops it all. The phrases are numbered in the order said, across starts, so the owner knows
which start a phrase belongs to (`get_next_phrase_number`). On macOS a microphone the user did not allow gives only
silence: after 3 s of it, listening stops and says why.
"""

from dataclasses import dataclass
from functools import partial

import numpy
from PySide6.QtCore import QObject, Signal

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE
from easy_saga.ml.phrase_detection import HeardPiece, PhraseDetector
from easy_saga.ui.common.ai_models import get_shared_speech_transcriber, is_speech_model_downloaded
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.microphone_capture import MicrophoneCapture

_SILENT_MICROPHONE_SAMPLES = 3 * SPEECH_SAMPLE_RATE  # only zeros for 3 s: the microphone is not allowed


@dataclass
class _Transcription:
    """A piece or a whole phrase waiting to be transcribed."""

    session: int
    phrase_number: int
    samples: numpy.ndarray
    is_whole_phrase: bool


class PhraseListener(QObject):
    """Listens while started; gives each phrase's words as they are heard, then the whole phrase."""

    piece_heard = Signal(int, str)  # phrase number, its words so far
    phrase_heard = Signal(int, str)  # phrase number, the whole phrase heard again
    busy_changed = Signal(bool)  # a transcription runs, or none
    stopped = Signal(str)  # listening stopped by itself: why (shown to the user)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._microphone = MicrophoneCapture(self)
        self._microphone.samples_heard.connect(self._on_samples_heard)
        self._phrase_detector = PhraseDetector()
        self._waiting: list[_Transcription] = []
        self._is_transcribing = False
        self._session = 0  # what was heard before `cancel` is dropped
        self._phrase_number = 0
        self._piece_texts: dict[int, list[str]] = {}
        self._language: str | None = None
        self._prompt = ""
        self._heard_count = 0
        self._is_sound_heard = False

    def start(self, language: str | None, prompt: str, longest_piece_seconds: float | None) -> str | None:
        """Start listening; the reason it cannot (rich text, a link to the speech model), else None.

        `language`: of the speech ("fr"), None to let the model hear it. `prompt`: earlier text for the model (names
        and cues it then spells as there). `longest_piece_seconds`: a phrase without a pause comes in pieces this long.
        """
        if not is_speech_model_downloaded():
            return self.tr('Speech model not downloaded: <a href="speech">Tools ▸ Rush analysis…</a>')
        if not self._microphone.start():
            return self.tr("No microphone found.")
        self._phrase_detector = PhraseDetector(longest_piece_seconds=longest_piece_seconds)
        self._language, self._prompt = language, prompt
        self._heard_count, self._is_sound_heard = 0, False
        return None

    def stop(self) -> None:
        """Stop listening; what was said is still transcribed and given."""
        if not self._microphone.is_recording():
            return
        self._microphone.stop()
        last_piece = self._phrase_detector.finish()
        if last_piece is not None:
            self._queue_piece(last_piece)
        self._transcribe_next()

    def cancel(self) -> None:
        """Stop listening and drop what was not given yet."""
        self._session += 1
        self._microphone.stop()
        self._waiting.clear()

    def get_next_phrase_number(self) -> int:
        """The number the next phrase said will have."""
        return self._phrase_number + 1

    def is_on(self) -> bool:
        """True while the microphone is listening."""
        return self._microphone.is_recording()

    def is_busy(self) -> bool:
        """True while something said is not given yet."""
        return self._is_transcribing or bool(self._waiting)

    def _on_samples_heard(self, speech_samples: numpy.ndarray) -> None:
        if not self._check_microphone_allowed(speech_samples):
            return
        for heard_piece in self._phrase_detector.add_samples(speech_samples):
            self._queue_piece(heard_piece)
        self._transcribe_next()

    def _check_microphone_allowed(self, speech_samples: numpy.ndarray) -> bool:
        """False (and stopped) when the microphone gave only silence for 3 s: on macOS, a microphone not allowed."""
        self._is_sound_heard = self._is_sound_heard or bool(numpy.any(speech_samples))
        self._heard_count += len(speech_samples)
        if self._is_sound_heard or self._heard_count < _SILENT_MICROPHONE_SAMPLES:
            return True
        self.cancel()
        self.stopped.emit(self.tr("No sound from the microphone: allow it in the system's privacy settings."))
        return False

    def _queue_piece(self, heard_piece: HeardPiece) -> None:
        if heard_piece.piece_number == 0:
            self._phrase_number += 1
            self._piece_texts[self._phrase_number] = []
        if heard_piece.is_phrase_end:
            # Heard again whole: its pieces still waiting are not needed.
            self._waiting = [waiting for waiting in self._waiting if waiting.phrase_number != self._phrase_number]
            self._waiting.append(
                _Transcription(self._session, self._phrase_number, heard_piece.phrase_samples, is_whole_phrase=True)
            )
            return
        last_waiting = self._waiting[-1] if self._waiting else None
        if last_waiting is not None and last_waiting.phrase_number == self._phrase_number:
            last_waiting.samples = numpy.concatenate((last_waiting.samples, heard_piece.samples))  # catch up
            return
        self._waiting.append(_Transcription(self._session, self._phrase_number, heard_piece.samples, False))

    def _transcribe_next(self) -> None:
        if self._is_transcribing or not self._waiting:
            return
        transcription = self._waiting.pop(0)
        self._set_transcribing(True)
        transcription_task = BackgroundTask(
            get_shared_speech_transcriber().transcribe_phrase,
            transcription.samples,
            self._language,
            self._build_prompt(transcription),
        )
        transcription_task.signals.succeeded.connect(partial(self._on_transcribed, transcription))
        transcription_task.signals.failed.connect(partial(self._on_transcription_failed, transcription))
        transcription_task.start()

    def _build_prompt(self, transcription: _Transcription) -> str:
        """The prompt, and for a piece the words of the phrase heard before it (they go on from there)."""
        if transcription.is_whole_phrase:
            return self._prompt
        return " ".join([self._prompt, *self._piece_texts.get(transcription.phrase_number, [])]).strip()

    def _on_transcribed(self, transcription: _Transcription, heard_text: str) -> None:
        self._set_transcribing(False)
        if transcription.session == self._session:
            if transcription.is_whole_phrase:
                self._piece_texts.pop(transcription.phrase_number, None)
                self.phrase_heard.emit(transcription.phrase_number, heard_text)
            elif transcription.phrase_number in self._piece_texts:  # not yet heard whole
                piece_texts = self._piece_texts[transcription.phrase_number]
                piece_texts.append(heard_text)
                self.piece_heard.emit(transcription.phrase_number, " ".join(piece_texts))
        self._transcribe_next()

    def _on_transcription_failed(self, transcription: _Transcription, error_message: str) -> None:
        self._set_transcribing(False)
        if transcription.session == self._session:
            self.cancel()
            self.stopped.emit(self.tr("Dictation stopped: {0}").format(error_message))
        self._transcribe_next()

    def _set_transcribing(self, is_transcribing: bool) -> None:
        self._is_transcribing = is_transcribing
        self.busy_changed.emit(self.is_busy())
