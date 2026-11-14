"""Turn short texts into vectors whose cosine similarity measures how close their meanings are.

Uses multilingual-e5-small (ONNX, int8): ~5 ms per short line on a laptop CPU.
The model is loaded on the first call, not when the app starts.
"""

import threading
from pathlib import Path

import numpy
import onnxruntime
from tokenizers import Tokenizer

# e5 models expect this prefix on texts compared with each other (symmetric tasks).
_E5_TEXT_PREFIX = "query: "
# Script directions are short: longer texts are cut, which keeps every batch fast.
_MAX_TOKENS_PER_TEXT = 128
_BATCH_SIZE = 32


class TextEmbedder:
    """Embeds texts with an e5 model stored in `model_folder` (model.onnx + tokenizer.json).

    Thread-safe: the model may be loaded and used from a background thread.
    """

    model_name = "multilingual-e5-small-int8"

    def __init__(self, model_folder: Path) -> None:
        self._model_folder = model_folder
        self._loading_lock = threading.Lock()
        self._session: onnxruntime.InferenceSession | None = None
        self._tokenizer: Tokenizer | None = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one normalized vector per text (so cosine similarity = dot product)."""
        self._load_model_once()
        text_vectors: list[list[float]] = []
        for batch_start in range(0, len(texts), _BATCH_SIZE):
            batch_texts = texts[batch_start : batch_start + _BATCH_SIZE]
            text_vectors.extend(self._embed_batch(batch_texts).tolist())
        return text_vectors

    def _load_model_once(self) -> None:
        with self._loading_lock:
            if self._session is not None:
                return
            tokenizer = Tokenizer.from_file(str(self._model_folder / "tokenizer.json"))
            tokenizer.enable_truncation(_MAX_TOKENS_PER_TEXT)
            tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>") or 0, pad_token="<pad>")
            self._tokenizer = tokenizer
            self._session = onnxruntime.InferenceSession(
                str(self._model_folder / "model.onnx"), providers=["CPUExecutionProvider"]
            )

    def _embed_batch(self, batch_texts: list[str]) -> numpy.ndarray:
        """Mean of the token vectors (ignoring padding), then L2 normalization, as e5 is trained."""
        encodings = self._tokenizer.encode_batch([_E5_TEXT_PREFIX + text for text in batch_texts])
        input_ids = numpy.array([encoding.ids for encoding in encodings], dtype=numpy.int64)
        attention_mask = numpy.array([encoding.attention_mask for encoding in encodings], dtype=numpy.int64)
        model_inputs = {"input_ids": input_ids, "attention_mask": attention_mask}
        expected_input_names = {model_input.name for model_input in self._session.get_inputs()}
        if "token_type_ids" in expected_input_names:
            model_inputs["token_type_ids"] = numpy.zeros_like(input_ids)
        token_vectors = self._session.run(None, model_inputs)[0]  # (batch, tokens, dimensions)
        token_weights = attention_mask[:, :, numpy.newaxis].astype(numpy.float32)
        text_vectors = (token_vectors * token_weights).sum(axis=1) / token_weights.sum(axis=1)
        return text_vectors / numpy.linalg.norm(text_vectors, axis=1, keepdims=True)
