"""Remember what the models answered, so reopening a script never runs them again.

Results are keyed by a hash of (model name, input text), so changing a model
never reuses its old answers. The cache is one JSON file; it is pure Python
(no model, no Qt), so it can be used and tested without the models.
"""

import hashlib
import json
import logging
import threading
from pathlib import Path
from typing import Protocol

_logger = logging.getLogger(__name__)
# Embedding values are rounded: much smaller file, no visible change in similarity.
_EMBEDDING_DECIMALS = 5


class TextEmbedderModel(Protocol):
    model_name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LabelRerankerModel(Protocol):
    model_name: str

    def rank_labels(self, question: str, labels: list[str]) -> list[float]: ...


class ModelResultCache:
    """Answers of the models, loaded from and saved to `cache_path`. Thread-safe."""

    def __init__(self, cache_path: Path) -> None:
        self._cache_path = cache_path
        self._lock = threading.Lock()
        self._results_by_key: dict[str, list[float]] = _read_cache_file(cache_path)
        self._has_unsaved_results = False

    def get(self, model_name: str, input_text: str) -> list[float] | None:
        with self._lock:
            return self._results_by_key.get(_build_cache_key(model_name, input_text))

    def put(self, model_name: str, input_text: str, model_result: list[float]) -> None:
        with self._lock:
            self._results_by_key[_build_cache_key(model_name, input_text)] = model_result
            self._has_unsaved_results = True

    def save(self) -> None:
        """Write the cache file if something new was added (problems are only logged)."""
        with self._lock:
            if not self._has_unsaved_results:
                return
            try:
                self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                self._cache_path.write_text(json.dumps(self._results_by_key), encoding="utf-8")
                self._has_unsaved_results = False
            except OSError as error:
                _logger.warning("Cannot save the AI cache %s: %s", self._cache_path, error)


class CachingTextEmbedder:
    """A text embedder that only computes the texts it has never seen."""

    def __init__(self, embedder: TextEmbedderModel, cache: ModelResultCache) -> None:
        self.model_name = embedder.model_name
        self._embedder = embedder
        self._cache = cache

    def embed(self, texts: list[str]) -> list[list[float]]:
        cached_vectors = [self._cache.get(self.model_name, text) for text in texts]
        missing_texts = list(dict.fromkeys(text for text, vector in zip(texts, cached_vectors) if vector is None))
        if missing_texts:
            for text, vector in zip(missing_texts, self._embedder.embed(missing_texts)):
                self._cache.put(self.model_name, text, [round(value, _EMBEDDING_DECIMALS) for value in vector])
        return [self._cache.get(self.model_name, text) for text in texts]


class CachingLabelReranker:
    """A label re-ranker that only asks the model the questions it has never asked."""

    def __init__(self, reranker: LabelRerankerModel, cache: ModelResultCache) -> None:
        self.model_name = reranker.model_name
        self.model = reranker  # for what is not cached (e.g. `answer_briefly`)
        self._reranker = reranker
        self._cache = cache

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        cache_input = "\n".join([question, *labels])
        cached_probabilities = self._cache.get(self.model_name, cache_input)
        if cached_probabilities is not None:
            return cached_probabilities
        label_probabilities = self._reranker.rank_labels(question, labels)
        self._cache.put(self.model_name, cache_input, label_probabilities)
        return label_probabilities


def _build_cache_key(model_name: str, input_text: str) -> str:
    return hashlib.sha1(f"{model_name}\n{input_text}".encode("utf-8")).hexdigest()


def _read_cache_file(cache_path: Path) -> dict[str, list[float]]:
    """Saved results, or an empty cache if the file is missing or unreadable."""
    if not cache_path.is_file():
        return {}
    try:
        saved_results = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        _logger.warning("Cannot read the AI cache %s: %s", cache_path, error)
        return {}
    return saved_results if isinstance(saved_results, dict) else {}
