"""Speech to text of an audio file, with time codes: a Whisper model run by faster-whisper.

The model runs on the Mac's GPU (CTranslate2's Metal backend, "mps") when there is one: about 3 times faster than the
CPU (a dictated phrase: 1 s instead of 3 s on an Apple M5). The backend is still marked experimental: if the model
cannot be loaded or run there, it is loaded again on the CPU and the work is done there. Elsewhere: the CPU.
The model is loaded on the first transcription (a few seconds), not when the app starts, then kept.
Voice activity detection skips the silences (a rush has many between takes): much faster, and Whisper does not
invent words in them. The language is detected per file, unless the model is for one language only.
The audio is decoded by `audio/speech_audio.py` (16 kHz mono), not by faster-whisper's own decoder.
Each segment is cut into its sentences from the time of its words (`transcript_sentences.py`): a rush whose takes
are separated by short pauses would otherwise come as one line holding every take.
A short phrase from the microphone (Livetyping, `transcribe_phrase`) is given as samples, with the same model.
"""

import logging
import threading
from collections.abc import Callable
from pathlib import Path

import ctranslate2
import numpy
from faster_whisper import WhisperModel
from faster_whisper.transcribe import Segment

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE, read_speech_audio
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.ml.transcript_sentences import TimedWord, split_into_sentences

SegmentCallback = Callable[[SubtitleSegment], None]
ProgressCallback = Callable[[int], None]  # percent of the file transcribed
CancelCheck = Callable[[], bool]

# int8 weights: about 4x less memory than float32, close accuracy, faster on a CPU (CTranslate2 runs them as float16
# on the Mac's GPU).
_COMPUTE_TYPE = "int8"
_GPU_DEVICE = "mps"
_CPU_DEVICE = "cpu"
_BEAM_SIZE = 5
# A dictated phrase: greedy decoding gave the same text as 5 beams in every test, and is quicker.
_PHRASE_BEAM_SIZE = 1
# Voice detection tuned for drama: shouts, cries and gasps score lower than words (default threshold 0.5), are short,
# and start abruptly. A lower threshold keeps them, at the cost of a few false lines (breaths, noises).
_VAD_PARAMETERS = {"threshold": 0.3, "min_speech_duration_ms": 100, "speech_pad_ms": 400}
# Whisper tends to leave out sounds that are not words; a prompt made of interjections makes it write them.
_INTERJECTIONS_PROMPT = "Ah ! Aaah ! Argh ! Aïe ! Hein ? Oh ! Pff… Hmm…"


_logger = logging.getLogger(__name__)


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
        self._device = _GPU_DEVICE if _count_gpu_devices() > 0 else _CPU_DEVICE
        self._has_given_segments = False  # in the file being transcribed: a failed one is then not retried

    def transcribe(
        self,
        audio_path: Path,
        on_segment: SegmentCallback,
        on_progress: ProgressCallback,
        is_cancelled: CancelCheck,
        is_voice_filtered: bool = True,
    ) -> tuple[str, tuple[SubtitleSegment, ...]]:
        """Transcribe `audio_path`: each line is given to `on_segment` as soon as it is found.

        `is_voice_filtered`: only the parts the voice detection hears as speech are transcribed (a rush: quick, and
        no words made up in its silences). A finished episode is not filtered: its voices over music, through a radio
        effect, are not always heard as speech (2 minutes of a battle were lost) and Whisper hears them well.

        Returns:
            The detected language ("fr"…) and every timed line, in order.

        Raises:
            TranscriptionCancelledError: `is_cancelled()` became True.
        """
        speech_samples = read_speech_audio(audio_path)
        try:
            return self._transcribe_samples(speech_samples, on_segment, on_progress, is_cancelled, is_voice_filtered)
        except TranscriptionCancelledError:
            raise
        except Exception as gpu_error:
            # Only before any line was given: a retry would give the first lines twice.
            if self._device == _CPU_DEVICE or self._has_given_segments:
                raise
            self._fall_back_to_cpu(gpu_error)
            return self._transcribe_samples(speech_samples, on_segment, on_progress, is_cancelled, is_voice_filtered)

    def _transcribe_samples(
        self,
        speech_samples: numpy.ndarray,
        on_segment: SegmentCallback,
        on_progress: ProgressCallback,
        is_cancelled: CancelCheck,
        is_voice_filtered: bool,
    ) -> tuple[str, tuple[SubtitleSegment, ...]]:
        """`transcribe` on the device the model is on now."""
        self._has_given_segments = False
        whisper_model = self.load_model()
        total_seconds = len(speech_samples) / SPEECH_SAMPLE_RATE
        found_segments, file_information = whisper_model.transcribe(
            speech_samples,
            language=self._forced_language,
            beam_size=_BEAM_SIZE,
            vad_filter=is_voice_filtered,
            vad_parameters=_VAD_PARAMETERS if is_voice_filtered else None,
            initial_prompt=_INTERJECTIONS_PROMPT,
            # Each window on its own: a mistake is not carried on (Whisper can loop on long audio otherwise).
            condition_on_previous_text=False,
            word_timestamps=True,  # to cut the segments into sentences
        )
        segments = []
        for found_segment in found_segments:  # a generator: the work is done while iterating
            if is_cancelled():
                raise TranscriptionCancelledError()
            for segment in _split_found_segment(found_segment):
                segments.append(segment)
                self._has_given_segments = True
                on_segment(segment)
            on_progress(_get_percent_done(found_segment.end, total_seconds))
        on_progress(100)
        return file_information.language, tuple(segments)

    def transcribe_phrase(self, speech_samples: numpy.ndarray, language: str | None, prompt: str) -> str:
        """The text of one short spoken phrase (16 kHz mono samples), for dictation.

        The phrase was cut from the microphone at the speaker's pause, so no voice detection here. `prompt` is given
        as earlier text: the model then writes its words as they are written there. `language` ("fr"…) is used
        unless the model is made for one language; None lets Whisper detect it.
        """
        try:
            return self._transcribe_phrase_samples(speech_samples, language, prompt)
        except Exception as gpu_error:
            if self._device == _CPU_DEVICE:
                raise
            self._fall_back_to_cpu(gpu_error)
            return self._transcribe_phrase_samples(speech_samples, language, prompt)

    def _transcribe_phrase_samples(self, speech_samples: numpy.ndarray, language: str | None, prompt: str) -> str:
        """`transcribe_phrase` on the device the model is on now."""
        whisper_model = self.load_model()
        found_segments, _phrase_information = whisper_model.transcribe(
            speech_samples,
            language=self._forced_language or language,
            beam_size=_PHRASE_BEAM_SIZE,
            initial_prompt=prompt,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        return " ".join(found_segment.text.strip() for found_segment in found_segments).strip()

    def load_model(self) -> WhisperModel:
        """Load the model on its first use (slow: seconds), then give the loaded one (on the CPU if the GPU fails)."""
        with self._loading_lock:
            if self._whisper_model is None:
                try:
                    self._whisper_model = self._create_model()
                except Exception as gpu_error:
                    if self._device == _CPU_DEVICE:
                        raise
                    _logger.warning("Speech model not loaded on the GPU, loaded on the CPU: %s", gpu_error)
                    self._device = _CPU_DEVICE
                    self._whisper_model = self._create_model()
            return self._whisper_model

    def _create_model(self) -> WhisperModel:
        return WhisperModel(
            str(self._model_folder),
            device=self._device,
            compute_type=_COMPUTE_TYPE,
            cpu_threads=self._cpu_thread_count,
        )

    def _fall_back_to_cpu(self, gpu_error: Exception) -> None:
        """The GPU failed a transcription: from now on the model runs on the CPU."""
        _logger.warning("Speech to text failed on the GPU, done on the CPU from now on: %s", gpu_error)
        with self._loading_lock:
            self._device = _CPU_DEVICE
            self._whisper_model = None


def _count_gpu_devices() -> int:
    """The Mac GPUs CTranslate2 can use (0 elsewhere, or with a CTranslate2 built without Metal)."""
    count_mps_devices = getattr(ctranslate2, "get_mps_device_count", None)
    if count_mps_devices is None:
        return 0
    try:
        return count_mps_devices()
    except RuntimeError:
        return 0


def _split_found_segment(found_segment: Segment) -> list[SubtitleSegment]:
    """The sentences of a faster-whisper segment; the segment whole when its words have no times."""
    whole_segment = SubtitleSegment(found_segment.start, found_segment.end, found_segment.text.strip())
    found_words = getattr(found_segment, "words", None) or []
    if not found_words or any(word.start is None or word.end is None for word in found_words):
        return [whole_segment]
    timed_words = [TimedWord(word.start, word.end, word.word) for word in found_words]
    return split_into_sentences(timed_words) or [whole_segment]


def _get_percent_done(seconds_done: float, total_seconds: float) -> int:
    if total_seconds <= 0:
        return 100
    return min(100, round(100 * seconds_done / total_seconds))
