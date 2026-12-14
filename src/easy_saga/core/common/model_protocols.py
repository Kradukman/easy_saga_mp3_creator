"""What the app asks of its AI models, one way for every feature: the core and `ml/` are written against these, the
models of `ml/` (and the tests' fakes) give them.

- `TextEmbeddingModel`: texts to vectors (the script's AI refinement, the sound library's words, CLAP's text side);
- `LabelRankingModel`: how well each label answers a question (the AI refinement's re-ranking);
- `AudioEmbeddingModel`: a sound to a vector comparable with texts (CLAP's audio side);
- `TextsEmbedder`: the same as a plain function (normalized vectors: the cosine is the dot product).
"""

from collections.abc import Callable
from typing import Protocol

import numpy

TextsEmbedder = Callable[[list[str]], list[list[float]]]


class TextEmbeddingModel(Protocol):
    """A model giving the vector of each text."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text."""


class LabelRankingModel(Protocol):
    """A model giving how well each label answers a question."""

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        """The probability of each label as the answer to the question."""


class AudioEmbeddingModel(Protocol):
    """A model turning a sound into a vector comparable with texts."""

    def embed_audio(self, samples_48k: numpy.ndarray) -> numpy.ndarray:
        """The vector of 48 kHz mono samples."""
