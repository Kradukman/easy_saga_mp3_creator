"""The next place after the current one, back to the first after the last."""

from easy_saga.core.episode.cycling import find_next_wrapping


def test_the_next_place_comes_and_wraps_after_the_last():
    assert find_next_wrapping([2, 5, 9], -1) == 2
    assert find_next_wrapping([2, 5, 9], 2) == 5  # at one: the following one
    assert find_next_wrapping([2, 5, 9], 9) == 2  # after the last: back to the first
    assert find_next_wrapping([], 3) is None
