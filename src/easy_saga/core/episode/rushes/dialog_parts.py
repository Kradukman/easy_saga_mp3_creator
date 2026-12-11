"""Where a clip (or a line heard) sits inside a dialog: the part of the dialog it says.

Scripts write a speech whole, Joe's then Frank's, but recordings and finished episodes cut them in parts and
interleave them: Joe "Hello Frank" / Frank "Hi" / Joe "I'm so happy to be here"… A part is the span of the dialog's
words (from the first to the last word matched, `normalize_words` indexes) a clip says; it is said well when the clip
is mostly the dialog's words (precision), alike to its span (similarity) and says most of it (coverage).

A part said on purpose is made of whole sentences or clauses of the dialog ("Hello Frank." / "I'm so happy to be
here."; "Non R2, il n'y a pas de télé ici," / "et cesse de draguer la carte mère."); a take stopped in the middle of
one is not (`is_on_sentences`). Shared by the rushes' linking and the finished episode's subtitles.
"""

import difflib
import re
from collections.abc import Sequence
from dataclasses import dataclass

from easy_saga.core.common.text_folding import split_words_with_spans

# What ends a sentence or a clause after a word: "." "?" "!" "…" "," ";" ":".
_SENTENCE_END_PATTERN = re.compile(r"[.?!…,;:]")


@dataclass(frozen=True)
class DialogPart:
    """The span of a dialog's words a clip says.

    Attributes:
        first_word, last_word: The span, in the dialog's words (both included).
        precision: The share of the clip's words found in the dialog.
        similarity: How alike the clip and the span are (0 to 1, words).
        coverage: The share of the span's words the clip says ("T'es mort" says 3 of "t'es tellement mort"'s 4).
    """

    first_word: int
    last_word: int
    precision: float
    similarity: float
    coverage: float = 1.0

    @property
    def word_count(self) -> int:
        """The number of the dialog's words in the part."""
        return self.last_word - self.first_word + 1


def find_dialog_part(clip_words: Sequence[str], dialog_words: Sequence[str]) -> DialogPart | None:
    """The part of the dialog the clip says (None when they share no word)."""
    if not clip_words or not dialog_words:
        return None
    matching_blocks = _list_matching_blocks(clip_words, dialog_words)
    if not matching_blocks:
        return None
    first_word = matching_blocks[0].b
    last_word = max(block.b + block.size for block in matching_blocks) - 1
    matched_count = sum(block.size for block in matching_blocks)
    span_words = list(dialog_words[first_word : last_word + 1])
    similarity = difflib.SequenceMatcher(None, list(clip_words), span_words, autojunk=False).ratio()
    span_length = last_word - first_word + 1
    return DialogPart(first_word, last_word, matched_count / len(clip_words), similarity, matched_count / span_length)


def find_sentence_ends(dialog_text: str) -> frozenset[int]:
    """The dialog's words that end a sentence or a clause (`normalize_words` indexes): followed by . ? ! … , ; or :,
    and the last one."""
    words = split_words_with_spans(dialog_text)
    sentence_ends = {len(words) - 1} if words else set()
    for word_index, (_word, _start, piece_end) in enumerate(words[:-1]):
        next_piece_start = words[word_index + 1][1]
        if next_piece_start == words[word_index][1]:
            continue  # "l'épée": the next word is in the same piece of text
        if _SENTENCE_END_PATTERN.search(dialog_text[piece_end - 1 : next_piece_start]):
            sentence_ends.add(word_index)
    return frozenset(sentence_ends)


def is_on_sentences(part: DialogPart, sentence_ends: frozenset[int]) -> bool:
    """The part starts a sentence or a clause and ends one: a part said on purpose, not a take stopped in one."""
    starts_a_sentence = part.first_word == 0 or part.first_word - 1 in sentence_ends
    return starts_a_sentence and part.last_word in sentence_ends


def are_parts_in_order(parts: Sequence[DialogPart], largest_overlap_words: int) -> bool:
    """Each part starts after the previous one ends, give or take `largest_overlap_words` (a retake would start the
    dialog again)."""
    previous_end = 0
    for part in parts:
        if part.first_word < previous_end - largest_overlap_words:
            return False
        previous_end = max(previous_end, part.last_word + 1)
    return True


def count_covered_words(spans: Sequence[tuple[int, int]]) -> int:
    """How many of a dialog's words the spans (first, last: both included) cover together, each word once."""
    covered: set[int] = set()
    for first_word, last_word in spans:
        covered.update(range(first_word, last_word + 1))
    return len(covered)


def _list_matching_blocks(clip_words: Sequence[str], dialog_words: Sequence[str]) -> list[difflib.Match]:
    matcher = difflib.SequenceMatcher(None, list(clip_words), list(dialog_words), autojunk=False)
    return [block for block in matcher.get_matching_blocks() if block.size]
