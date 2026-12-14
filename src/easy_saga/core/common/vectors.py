"""Vectors made unit length and compared, one way (text, voice and sound embeddings).

Unit vectors are compared by their dot product (their cosine similarity). A zero vector stays zero (never a division
by zero).
"""

from collections.abc import Sequence

import numpy

_SMALLEST_LENGTH = 1e-9


def normalize(vector: numpy.ndarray) -> numpy.ndarray:
    """The vector at unit length."""
    return vector / max(float(numpy.linalg.norm(vector)), _SMALLEST_LENGTH)


def normalize_rows(rows: numpy.ndarray) -> numpy.ndarray:
    """Each row at unit length."""
    return rows / numpy.maximum(numpy.linalg.norm(rows, axis=1, keepdims=True), _SMALLEST_LENGTH)


def dot(first_vector: Sequence[float], second_vector: Sequence[float]) -> float:
    """Dot product of two plain vectors (the cosine similarity when both are unit vectors)."""
    return sum(
        first_value * second_value for first_value, second_value in zip(first_vector, second_vector, strict=True)
    )
