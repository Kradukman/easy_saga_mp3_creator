"""Texts quoted for Reaper's files, one way (Reaper has no escape character)."""

import pytest

from easy_saga.core.reaper.reaper_text import (
    find_chunk_end,
    list_own_line_indexes,
    list_sub_chunks,
    quote_for_reaper,
    split_reaper_line,
)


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


TRACK_LINES = (
    "  <TRACK",
    "    NAME Joe",
    "    <FXCHAIN",
    "      <VST ReaEQ",
    "      >",
    "    >",
    "    ISBUS 0 0",
    "    <VOLENV2",
    "    >",
    "  >",
)


def test_a_chunks_own_settings_leave_its_sub_chunks_out():
    assert [TRACK_LINES[index].strip() for index in list_own_line_indexes(TRACK_LINES)] == ["NAME Joe", "ISBUS 0 0"]


def test_each_sub_chunk_is_listed_whole_and_stripped():
    assert list_sub_chunks(TRACK_LINES) == [["<FXCHAIN", "<VST ReaEQ", ">", ">"], ["<VOLENV2", ">"]]


def test_a_chunk_end_is_its_closing_line_and_an_unclosed_chunk_says_so_when_asked():
    assert find_chunk_end(TRACK_LINES, 2) == 5
    unclosed_lines = TRACK_LINES[:4]
    assert find_chunk_end(unclosed_lines, 0) == len(unclosed_lines) - 1
    with pytest.raises(ValueError):
        find_chunk_end(unclosed_lines, 0, must_close=True)
