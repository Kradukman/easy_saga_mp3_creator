"""Texts quoted for Reaper's files, one way (Reaper has no escape character)."""

import pytest

from easy_saga.core.common.reaper_text import quote_for_reaper, split_reaper_line


@pytest.mark.parametrize(
    ("text", "quoted"),
    [
        ("rain.wav", '"rain.wav"'),
        ('rain "heavy".wav', "'rain \"heavy\".wav'"),
        ("""l'eau "froide".wav""", """`l'eau "froide".wav`"""),
        ("""a`b 'c' "d".wav""", """`a'b 'c' "d".wav`"""),  # all three: the backticks become single quotes
    ],
)
def test_a_text_is_quoted_with_the_first_quote_it_does_not_hold(text, quoted):
    assert quote_for_reaper(text) == quoted


@pytest.mark.parametrize(
    ("line", "words"),
    [
        ('    NAME "Joe 1"', ["NAME", "Joe 1"]),
        ("NAME Neli", ["NAME", "Neli"]),
        ("""NAME 'rain "heavy"' 2""", ["NAME", 'rain "heavy"', "2"]),
        ("AUXRECV 4 0 1 ''", ["AUXRECV", "4", "0", "1", ""]),
    ],
)
def test_a_line_is_split_into_its_words_unquoted(line, words):
    assert split_reaper_line(line) == words


def test_a_quoted_text_reads_back_as_it_was():
    text = """l'eau "froide".wav"""
    assert split_reaper_line("FILE " + quote_for_reaper(text)) == ["FILE", text]
