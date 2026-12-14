"""Tests of core/common/sentence_ends.py: which words end a sentence."""

import pytest

from easy_saga.core.common.sentence_ends import is_sentence_end


@pytest.mark.parametrize("word_text", ["arrive.", " Viens!", "vrai?", "enfin…", "partir.»", "dit.)", "ça?!"])
def test_a_word_ending_with_a_mark_ends_a_sentence(word_text):
    assert is_sentence_end(word_text)


@pytest.mark.parametrize("word_text", ["Comment", "Bon,", "M.", "Mme.", "dr.", "etc.", ""])
def test_a_plain_word_or_an_abbreviation_does_not(word_text):
    assert not is_sentence_end(word_text)
