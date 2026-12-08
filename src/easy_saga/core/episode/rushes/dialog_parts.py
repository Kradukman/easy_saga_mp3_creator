"""Where a clip (or a line heard) sits inside a dialog: the part of the dialog it says.

Scripts write a speech whole, Joe's then Frank's, but recordings and finished episodes cut them in parts and
interleave them: Joe "Hello Frank" / Frank "Hi" / Joe "I'm so happy to be here"… A part is the span of the dialog's
words (from the first to the last word matched, `normalize_words` indexes) a clip says; it is said well when the clip
is mostly the dialog's words (precision) and alike to its span (similarity). Shared by the rushes' linking and the
finished episode's subtitles.
"""

import difflib
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class DialogPart:
    """The span of a dialog's words a clip says.

    Attributes:
        first_word, last_word: The span, in the dialog's words (both included).
        precision: The share of the clip's words found in the dialog.
        similarity: How alike the clip and the span are (0 to 1, words).
    """

    first_word: int
    last_word: int
    precision: float
    similarity: float

    @property
    def word_count(self) -> int:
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
    return DialogPart(first_word, last_word, matched_count / len(clip_words), similarity)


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
