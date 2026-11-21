"""Speech to text of an audio file, with time codes: a Whisper model run by faster-whisper, on the CPU.

The model is loaded on the first transcription (a few seconds), not when the app starts, then kept.
Voice activity detection skips the silences (a rush has many between takes): much faster, and Whisper does not
invent words in them. The language is detected per file, unless the model is for one language only.
The audio is decoded by `audio/speech_audio.py` (16 kHz mono), not by faster-whisper's own decoder.
"""

import threading
from collections.abc import Callable
from pathlib import Path

from faster_whisper import WhisperModel

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE, read_speech_audio
from easy_saga.audio.srt_file import SubtitleSegment

SegmentCallback = Callable[[SubtitleSegment], None]
ProgressCallback = Callable[[int], None]  # percent of the file transcribed
CancelCheck = Callable[[], bool]

# int8 weights: about 4x less memory than float32, close accuracy, faster on a CPU.
_COMPUTE_TYPE = "int8"
_BEAM_SIZE = 5
# Voice detection tuned for drama: shouts, cries and gasps score lower than words (default threshold 0.5), are short,
# and start abruptly. A lower threshold keeps them, at the cost of a few false lines (breaths, noises).
_VAD_PARAMETERS = {"threshold": 0.3, "min_speech_duration_ms": 100, "speech_pad_ms": 400}
# Whisper tends to leave out sounds that are not words; a prompt made of interjections makes it write them.
_INTERJECTIONS_PROMPT = "Ah ! Aaah ! Argh ! Aïe ! Hein ? Oh ! Pff… Hmm…"


class TranscriptionCancelledError(Exception):
    """The user cancelled the transcription (or quit the app)."""


class SpeechTranscriber:
    """Transcribes audio files with the Whisper model stored in `model_folder` (CTranslate2 format).

    `forced_language` ("en"…) is for a model made for one language; None lets Whisper detect it per file.
    Thread-safe for loading; transcriptions run one at a time (the caller's queue sees to it).
    """

    def __init__(self, model_folder: Path, forced_language: str | None = None, cpu_thread_count: int = 0) -> None:
        self._model_folder = model_folder
        self._forced_language = forced_language
        self._cpu_thread_count = cpu_thread_count  # 0: let CTranslate2 choose
        self._loading_lock = threading.Lock()
        self._whisper_model: WhisperModel | None = None

    def transcribe(
        self,
        audio_path: Path,
        on_segment: SegmentCallback,
        on_progress: ProgressCallback,
        is_cancelled: CancelCheck,
    ) -> tuple[str, tuple[SubtitleSegment, ...]]:
        """Transcribe `audio_path`: each line is given to `on_segment` as soon as it is found.

        Returns:
            The detected language ("fr"…) and every timed line, in order.

        Raises:
            TranscriptionCancelledError: `is_cancelled()` became True.
        """
        whisper_model = self.load_model()
        speech_samples = read_speech_audio(audio_path)
        total_seconds = len(speech_samples) / SPEECH_SAMPLE_RATE
        found_segments, file_information = whisper_model.transcribe(
            speech_samples,
            language=self._forced_language,
            beam_size=_BEAM_SIZE,
            vad_filter=True,
            vad_parameters=_VAD_PARAMETERS,
            initial_prompt=_INTERJECTIONS_PROMPT,
            # Each window on its own: a mistake is not carried on (Whisper can loop on long audio otherwise).
            condition_on_previous_text=False,
        )
        segments = []
        for found_segment in found_segments:  # a generator: the work is done while iterating
            if is_cancelled():
                raise TranscriptionCancelledError()
            segment = SubtitleSegment(found_segment.start, found_segment.end, found_segment.text.strip())
            segments.append(segment)
            on_segment(segment)
            on_progress(_get_percent_done(found_segment.end, total_seconds))
        on_progress(100)
        return file_information.language, tuple(segments)

    def load_model(self) -> WhisperModel:
        """Load the model on its first use (slow: seconds), then give the loaded one."""
        with self._loading_lock:
            if self._whisper_model is None:
                self._whisper_model = WhisperModel(
                    str(self._model_folder),
                    device="cpu",
                    compute_type=_COMPUTE_TYPE,
                    cpu_threads=self._cpu_thread_count,
                )
            return self._whisper_model


def _get_percent_done(seconds_done: float, total_seconds: float) -> int:
    if total_seconds <= 0:
        return 100
    return min(100, round(100 * seconds_done / total_seconds))
