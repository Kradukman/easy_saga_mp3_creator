"""Texts quoted for Reaper's files, one way (Reaper has no escape character)."""

import pytest

from easy_saga.core.common.reaper_text import quote_for_reaper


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
