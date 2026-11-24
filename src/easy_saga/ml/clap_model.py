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

from easy_saga.ml.clap_audio_features import build_clap_inputs

_TEXT_PROMPT = "This is a sound of {0}"
_AUDIO_MODEL_FILE_NAME = "audio_model.onnx"
_TEXT_MODEL_FILE_NAME = "text_model.onnx"
_TOKENIZER_FILE_NAME = "tokenizer.json"


class ClapModel:
    """The CLAP model of `model_folder`; thread-safe for loading, one sound at a time."""

    model_name = "clap-htsat-unfused-int8"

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
        return _normalise(window_vectors.mean(axis=0))

    def embed(self, texts: list[str]) -> list[list[float]]:
        """The normalised vector of each word or phrase (the `TextEmbedderModel` protocol, so it can be cached)."""
        self._load_once()
        text_vectors = []
        for text in texts:
            token_ids = numpy.array([self._tokenizer.encode(_TEXT_PROMPT.format(text)).ids], dtype=numpy.int64)
            text_vectors.append(_normalise(self._text_session.run(None, {"input_ids": token_ids})[0][0]).tolist())
        return text_vectors

    def _load_once(self) -> None:
        with self._loading_lock:
            if self._audio_session is not None:
                return
            session_options = onnxruntime.SessionOptions()
            session_options.intra_op_num_threads = self._cpu_thread_count
            self._tokenizer = Tokenizer.from_file(str(self._model_folder / _TOKENIZER_FILE_NAME))
            self._text_session = self._build_session(_TEXT_MODEL_FILE_NAME, session_options)
            self._audio_session = self._build_session(_AUDIO_MODEL_FILE_NAME, session_options)

    def _build_session(
        self, file_name: str, session_options: onnxruntime.SessionOptions
    ) -> onnxruntime.InferenceSession:
        return onnxruntime.InferenceSession(
            str(self._model_folder / file_name), session_options, providers=["CPUExecutionProvider"]
        )


def _normalise(vector: numpy.ndarray) -> numpy.ndarray:
    return vector / max(float(numpy.linalg.norm(vector)), 1e-9)
