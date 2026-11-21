"""Voice signatures of the clips of a rush: one vector per clip, close for clips said by the same voice.

The rush is read once (16 kHz mono, `audio/speech_audio.py`); each clip's samples go through a speaker embedding
model run by sherpa-onnx on the CPU. The vectors are normalised, so their dot product is their cosine similarity.
"""

import threading
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy
import sherpa_onnx

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE, read_speech_audio
from easy_saga.ml.speech_transcriber import CancelCheck, TranscriptionCancelledError

ProgressCallback = Callable[[int], None]  # percent done
ClipTimes = tuple[float, float]  # (start, end) in seconds
_SHORTEST_CLIP_SAMPLES = SPEECH_SAMPLE_RATE // 10  # the model needs a little audio: shorter clips are padded


class VoiceEmbedder:
    """One voice model, loaded on its first use and kept (thread-safe for loading; one rush at a time)."""

    def __init__(self, model_path: Path, cpu_thread_count: int = 1) -> None:
        self._model_path = model_path
        self._cpu_thread_count = max(1, cpu_thread_count)
        self._loading_lock = threading.Lock()
        self._extractor: sherpa_onnx.SpeakerEmbeddingExtractor | None = None

    def compute_signatures(
        self,
        audio_path: Path,
        clip_times: Sequence[ClipTimes],
        on_progress: ProgressCallback,
        is_cancelled: CancelCheck,
    ) -> numpy.ndarray:
        """The normalised voice signature of each clip, one row per clip (empty when there is no clip).

        Raises:
            TranscriptionCancelledError: `is_cancelled()` became True.
        """
        extractor = self._load_model_once()
        speech_samples = read_speech_audio(audio_path)
        signatures = []
        for clip_index, (start_seconds, end_seconds) in enumerate(clip_times):
            if is_cancelled():
                raise TranscriptionCancelledError()
            clip_samples = speech_samples[
                round(start_seconds * SPEECH_SAMPLE_RATE) : round(end_seconds * SPEECH_SAMPLE_RATE)
            ]
            if len(clip_samples) < _SHORTEST_CLIP_SAMPLES:
                clip_samples = numpy.pad(clip_samples, (0, _SHORTEST_CLIP_SAMPLES - len(clip_samples)))
            stream = extractor.create_stream()
            stream.accept_waveform(SPEECH_SAMPLE_RATE, clip_samples)
            stream.input_finished()
            signatures.append(numpy.asarray(extractor.compute(stream), dtype=numpy.float32))
            on_progress(round(100 * (clip_index + 1) / len(clip_times)))
        if not signatures:
            return numpy.zeros((0, 0), dtype=numpy.float32)
        signature_rows = numpy.array(signatures)
        lengths = numpy.linalg.norm(signature_rows, axis=1, keepdims=True)
        return signature_rows / numpy.maximum(lengths, 1e-9)

    def _load_model_once(self) -> sherpa_onnx.SpeakerEmbeddingExtractor:
        with self._loading_lock:
            if self._extractor is None:
                config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                    model=str(self._model_path), num_threads=self._cpu_thread_count
                )
                self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
            return self._extractor
