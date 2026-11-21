"""Cut a Whisper segment into its sentences, from the time of each word.

Whisper gives one segment per window of speech it is fed: when the pauses between the takes of a rush are short
(under the voice detection's 2 s of silence), the whole rush can come as one segment holding every take. Its words
still have their own times and Whisper's punctuation ends the sentences, so each sentence becomes a line.
The parts of a dialog said as several sentences are joined back by the linking (`dialog_matching`).

A sentence ends at a word ending with . ? ! or … (closing quotes after it allowed), except a short abbreviation
("M.", "Dr."). It starts at its first word and ends at its last word that is not punctuation alone: Whisper writes
"?" or "!" as a word of its own whose time holds the pause after the sentence.
"""

import re
from dataclasses import dataclass

from easy_saga.audio.srt_file import SubtitleSegment

_SENTENCE_END_PATTERN = re.compile(r"[.?!…]+[\"'»”)\]]*$")
_PUNCTUATION_ONLY_PATTERN = re.compile(r"^\W+$")
_ABBREVIATIONS = frozenset({"m.", "mme.", "mlle.", "dr.", "mr.", "mrs.", "ms.", "st.", "vs.", "etc."})


@dataclass(frozen=True)
class TimedWord:
    """A word of a transcript with its time (seconds); its text keeps Whisper's leading space (" Comment", "-il")."""

    start_seconds: float
    end_seconds: float
    text: str


def split_into_sentences(words: list[TimedWord]) -> list[SubtitleSegment]:
    """One line per sentence of `words`, timed from its words (nothing when there are no words)."""
    sentences: list[list[TimedWord]] = [[]]
    for word in words:
        sentences[-1].append(word)
        if _is_sentence_end(word.text):
            sentences.append([])
    return [_build_sentence_segment(sentence_words) for sentence_words in sentences if _has_spoken_word(sentence_words)]


def _is_sentence_end(word_text: str) -> bool:
    stripped_text = word_text.strip()
    if stripped_text.lower() in _ABBREVIATIONS:
        return False
    return bool(_SENTENCE_END_PATTERN.search(stripped_text))


def _is_punctuation_only(word_text: str) -> bool:
    return bool(_PUNCTUATION_ONLY_PATTERN.match(word_text.strip()))


def _has_spoken_word(sentence_words: list[TimedWord]) -> bool:
    return any(not _is_punctuation_only(word.text) for word in sentence_words)


def _build_sentence_segment(sentence_words: list[TimedWord]) -> SubtitleSegment:
    spoken_words = [word for word in sentence_words if not _is_punctuation_only(word.text)]
    sentence_text = "".join(word.text for word in sentence_words).strip()
    return SubtitleSegment(spoken_words[0].start_seconds, spoken_words[-1].end_seconds, sentence_text)
