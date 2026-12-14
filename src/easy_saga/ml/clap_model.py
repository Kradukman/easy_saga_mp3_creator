"""Sounds and words in one space: LAION CLAP (ONNX, int8) gives a vector per sound and per word, and the closer two
vectors are (cosine), the better the word describes the sound. Lets the sound library be tagged with any word.

Both halves are loaded on their first use. A word is asked as "This is a sound of <word>", the sentence CLAP was
trained to match. The text model takes no attention mask, so each text is run alone (no padding).
"""

import threading
from pathlib import Path

import numpy
import onnxruntime
from tokenizers import Tokenizer

from easy_saga.core.common.vectors import normalize
from easy_saga.ml.clap_audio_features import build_clap_inputs
from easy_saga.ml.model_files import (
    CLAP_AUDIO_MODEL_FILE_NAME,
    CLAP_SOUND_MODEL,
    CLAP_TEXT_MODEL_FILE_NAME,
    TOKENIZER_FILE_NAME,
)
from easy_saga.ml.onnx_session import build_cpu_session, load_tokenizer

_TEXT_PROMPT = "This is a sound of {0}"


class ClapModel:
    """The CLAP model of `model_folder`; thread-safe for loading, one sound at a time."""

    model_name = CLAP_SOUND_MODEL.name  # the cache's key

    def __init__(self, model_folder: Path, cpu_thread_count: int = 1) -> None:
        self._model_folder = model_folder
        self._cpu_thread_count = max(1, cpu_thread_count)
        self._loading_lock = threading.Lock()
        self._audio_session: onnxruntime.InferenceSession | None = None
        self._text_session: onnxruntime.InferenceSession | None = None
        self._tokenizer: Tokenizer | None = None

    def embed_audio(self, samples_48k: numpy.ndarray) -> numpy.ndarray:
        """The normalised vector (512) of 48 kHz mono samples; a long sound's windows are averaged."""
        self._load_once()
        window_vectors = self._audio_session.run(None, {"input_features": build_clap_inputs(samples_48k)})[0]
        return normalize(window_vectors.mean(axis=0))

    def embed(self, texts: list[str]) -> list[list[float]]:
        """The normalised vector of each word or phrase (the `TextEmbeddingModel` protocol, so it can be cached)."""
        self._load_once()
        text_vectors = []
        for text in texts:
            token_ids = numpy.array([self._tokenizer.encode(_TEXT_PROMPT.format(text)).ids], dtype=numpy.int64)
            text_vectors.append(normalize(self._text_session.run(None, {"input_ids": token_ids})[0][0]).tolist())
        return text_vectors

    def _load_once(self) -> None:
        with self._loading_lock:
            if self._audio_session is not None:
                return
            self._tokenizer = load_tokenizer(self._model_folder / TOKENIZER_FILE_NAME)
            self._text_session = build_cpu_session(
                self._model_folder / CLAP_TEXT_MODEL_FILE_NAME, self._cpu_thread_count
            )
            self._audio_session = build_cpu_session(
                self._model_folder / CLAP_AUDIO_MODEL_FILE_NAME, self._cpu_thread_count
            )
