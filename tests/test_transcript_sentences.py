"""Tests for cutting a Whisper segment into sentences from its words' times."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.ml.transcript_sentences import TimedWord, split_into_sentences

# The words Whisper large-v3-turbo found in a 28 s rush whose takes were transcribed as one segment (start of it).
_RUSH_WORDS = [
    (5.14, 5.50, " Je"), (5.50, 5.86, " prends"), (5.86, 6.02, " mon"), (6.02, 6.80, " script…"),
    (6.80, 8.24, " Comment"), (8.24, 8.48, " cela"), (8.48, 8.70, " se"), (8.70, 8.84, " fait"),
    (8.84, 9.08, "-il"), (9.08, 9.94, " ?"),
    (9.94, 10.62, " Comment"), (10.62, 10.76, " ça"), (10.76, 10.86, " se"), (10.86, 11.02, " fait"),
    (11.02, 12.28, " ?"),
    (20.64, 20.86, " T"), (20.86, 20.96, "'es"), (20.96, 21.20, " mort"), (21.20, 21.40, " !"),
]  # fmt: skip


def _build_words(word_rows: list[tuple[float, float, str]]) -> list[TimedWord]:
    return [TimedWord(start, end, text) for start, end, text in word_rows]


def test_a_segment_holding_several_takes_becomes_one_line_per_sentence():
    sentences = split_into_sentences(_build_words(_RUSH_WORDS))

    assert sentences == [
        SubtitleSegment(5.14, 6.80, "Je prends mon script…"),
        SubtitleSegment(6.80, 9.08, "Comment cela se fait-il ?"),  # ends with "-il": the "?" holds the pause
        SubtitleSegment(9.94, 11.02, "Comment ça se fait ?"),
        SubtitleSegment(20.64, 21.20, "T'es mort !"),
    ]


def test_words_after_the_last_punctuation_are_a_sentence_too():
    sentences = split_into_sentences(_build_words([(1.0, 1.5, " Oui."), (2.0, 2.4, " Bon"), (2.4, 2.9, " alors")]))

    assert sentences == [SubtitleSegment(1.0, 1.5, "Oui."), SubtitleSegment(2.0, 2.9, "Bon alors")]


def test_an_abbreviation_or_a_quote_after_the_mark():
    word_rows = [(0.0, 0.3, " M."), (0.3, 0.8, " Dupont"), (0.8, 1.2, " arrive."), (1.5, 2.0, " «Va-t'en!»")]

    sentences = split_into_sentences(_build_words(word_rows))

    assert [sentence.text for sentence in sentences] == ["M. Dupont arrive.", "«Va-t'en!»"]


def test_no_words_no_sentence():
    assert split_into_sentences([]) == []
    assert split_into_sentences(_build_words([(0.0, 0.5, " …")])) == []
