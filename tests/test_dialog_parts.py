"""Where a clip sits inside a dialog: its part, in order or not, and the words the parts cover together."""

from easy_saga.core.episode.rushes.dialog_matching import normalize_words
from easy_saga.core.episode.rushes.dialog_parts import (
    DialogPart,
    are_parts_in_order,
    count_covered_words,
    find_dialog_part,
)

_JOE = normalize_words("Hello Frank. I'm so happy to be here. Are you ready to give me one of your famous whisky?")


def test_a_sentence_of_a_dialog_is_its_part():
    part = find_dialog_part(normalize_words("I'm so happy to be here"), _JOE)

    assert (part.first_word, part.last_word, part.word_count) == (2, 8, 7)
    assert part.precision == part.similarity == part.coverage == 1.0


def test_a_part_said_otherwise_is_less_alike():
    part = find_dialog_part(normalize_words("Hello Franky"), _JOE)

    assert (part.first_word, part.last_word) == (0, 0)
    assert part.precision == 0.5


def test_no_part_without_a_shared_word():
    assert find_dialog_part(normalize_words("Bonjour"), _JOE) is None
    assert find_dialog_part([], _JOE) is None


def test_parts_must_follow_each_other_but_may_repeat_a_word():
    first, second, third = DialogPart(0, 1, 1, 1), DialogPart(2, 8, 1, 1), DialogPart(8, 20, 1, 1)

    assert are_parts_in_order([first, second, third], largest_overlap_words=1)
    assert not are_parts_in_order([second, first], largest_overlap_words=1)  # a retake starts it again


def test_parts_cover_a_dialog_together_each_word_once():
    assert count_covered_words([(0, 1), (2, 8), (5, 10)]) == 11
    assert count_covered_words([]) == 0
