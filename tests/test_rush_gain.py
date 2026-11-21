"""The volume changes of a rush: passages, added gains, resets, factors."""

import numpy
import pytest

from easy_saga.core.episode.rushes.rush_gain import (
    GainPassage,
    RushGain,
    get_gain_db_at,
    get_gain_factors,
    is_gain_changed_between,
    with_gain_added,
    with_gain_reset,
)


def test_gains_add_up_on_overlapping_spans():
    rush_gain = with_gain_added(with_gain_added(RushGain(), 1.0, 2.0, 6.0), 1.5, 3.0, 3.0)
    assert rush_gain.passages == (GainPassage(1.0, 1.5, 6.0), GainPassage(1.5, 2.0, 9.0), GainPassage(2.0, 3.0, 3.0))


def test_a_reset_brings_a_span_back_to_zero():
    rush_gain = with_gain_added(with_gain_added(RushGain(), 1.0, 2.0, 6.0), 1.5, 3.0, 3.0)
    assert with_gain_reset(rush_gain, 1.5, 2.5).passages == (GainPassage(1.0, 1.5, 6.0), GainPassage(2.5, 3.0, 3.0))
    assert with_gain_reset(rush_gain, 0.0, 10.0) == RushGain()


def test_gains_are_clamped_and_equal_touching_passages_merged():
    rush_gain = with_gain_added(RushGain(), 0.0, 1.0, 40.0)
    assert rush_gain.passages == (GainPassage(0.0, 1.0, 24.0),)
    joined = with_gain_added(with_gain_added(RushGain(), 0.0, 1.0, 3.0), 1.0, 2.0, 3.0)
    assert joined.passages == (GainPassage(0.0, 2.0, 3.0),)
    assert with_gain_added(joined, 0.0, 2.0, -3.0) == RushGain()  # back to 0 dB: nothing left


def test_factors_at_given_times():
    rush_gain = with_gain_added(RushGain(), 1.0, 2.0, 6.0)
    factors = get_gain_factors(rush_gain, numpy.array([0.5, 1.0, 1.5, 2.0, 2.5]))
    assert factors == pytest.approx([1.0, 1.995, 1.995, 1.0, 1.0], abs=0.001)
    assert is_gain_changed_between(rush_gain, 1.8, 3.0)
    assert not is_gain_changed_between(rush_gain, 2.0, 3.0)


def test_the_gain_at_a_time_is_its_passage_gain_and_0_db_elsewhere():
    rush_gain = RushGain((GainPassage(1.0, 2.0, 6.0),))
    assert [get_gain_db_at(rush_gain, time_seconds) for time_seconds in (0.5, 1.0, 1.9, 2.0)] == [0.0, 6.0, 6.0, 0.0]
