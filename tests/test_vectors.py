"""Vectors made unit length and compared one way."""

import numpy
import pytest

from easy_saga.core.common.vectors import centroid, dot, normalize, normalize_rows


def test_a_vector_and_rows_are_made_unit_length():
    assert numpy.allclose(normalize(numpy.array([3.0, 4.0])), [0.6, 0.8])
    assert numpy.allclose(numpy.linalg.norm(normalize_rows(numpy.array([[3.0, 4.0], [0.0, 2.0]])), axis=1), [1, 1])


def test_a_zero_vector_stays_zero():
    assert not normalize(numpy.zeros(3)).any()
    assert not normalize_rows(numpy.zeros((2, 3))).any()


def test_the_dot_product_of_plain_vectors():
    assert dot([0.6, 0.8], [0.6, 0.8]) == 1.0


def test_a_centroid_is_the_mean_at_unit_length():
    assert centroid(numpy.array([[1.0, 0.0], [0.0, 1.0]])) == pytest.approx([0.7071068, 0.7071068])
