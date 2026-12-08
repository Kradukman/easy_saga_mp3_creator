"""Exchanges of a finished episode: the heard lines that are parts of the dialogs near them.

The script writes Joe's speech whole, then Frank's; the episode says "Hello Frank" / "Hi" / "I'm so happy to be
here" / "Good to see you Joe" / "Are you ready…". The alignment in order (`transcript_alignment.py`) links one run of
lines to each dialog; the lines left are looked for here among the parts of the dialogs around them: those of the
lines linked just before and after (anchors), and `exchange_reach_dialogs` more on each side, the dialogs already
linked included. A line is a part of a dialog (`dialog_parts.find_dialog_part`) when alike enough to the span it says,
long enough, not saying again a span already heard, and after the parts heard before it (a dialog is said in order).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from easy_saga.core.common.configuration.sections import AlignmentRules
from easy_saga.core.episode.rushes.dialog_parts import DialogPart, find_dialog_part


@dataclass(frozen=True)
class ExchangeAnchor:
    """Heard lines [first_segment, last_segment] already linked to dialogs [first_dialog, last_dialog] (positions);
    `part`: the span of the dialog they say, when known."""

    first_segment: int
    last_segment: int
    first_dialog: int
    last_dialog: int
    part: tuple[int, int] | None = None


@dataclass(frozen=True)
class ExchangePart:
    """A heard line found to be a part of a dialog (its position)."""

    segment_index: int
    dialog_index: int
    part: DialogPart


# Among the candidate parts of a line (alike enough, short ones included), the one to keep (None: none): by default
# the most alike of those long enough (`choose_most_alike`); with the voices,
# `character_voices.build_voice_part_chooser`.
PartChooser = Callable[[int, list[ExchangePart]], ExchangePart | None]


def find_exchange_parts(
    segment_words: Sequence[list[str]],
    dialog_words: Sequence[list[str]],
    anchors: Sequence[ExchangeAnchor],
    rules: AlignmentRules,
    choose_part: PartChooser | None = None,
) -> list[ExchangePart]:
    """The heard lines left (in no anchor) that are parts of dialogs near them, in time order."""
    linked_segments = {index for anchor in anchors for index in range(anchor.first_segment, anchor.last_segment + 1)}
    heard_spans = _list_heard_spans(anchors)  # dialog → [(segment, span)] heard so far
    sorted_anchors = sorted(anchors, key=lambda anchor: anchor.first_segment)
    found: list[ExchangePart] = []
    for segment_index, words in enumerate(segment_words):
        if segment_index in linked_segments or not words:
            continue
        candidates = [
            ExchangePart(segment_index, dialog_index, part)
            for dialog_index in _list_near_dialogs(sorted_anchors, segment_index, len(dialog_words), rules)
            if (part := find_dialog_part(words, dialog_words[dialog_index])) is not None
            and _is_new_part(part, segment_index, heard_spans.get(dialog_index, []), rules)
        ]
        chosen = (choose_part or (lambda _segment, parts: choose_most_alike(parts, rules)))(segment_index, candidates)
        if chosen is not None:
            found.append(chosen)
            heard_spans.setdefault(chosen.dialog_index, []).append(
                (segment_index, (chosen.part.first_word, chosen.part.last_word))
            )
    return found


def is_alike_part(part: DialogPart, rules: AlignmentRules) -> bool:
    """Alike enough to the span it says, mostly the dialog's words; its length is checked apart."""
    return part.similarity >= rules.part_smallest_similarity and part.precision >= rules.part_smallest_precision


def choose_most_alike(candidates: list[ExchangePart], rules: AlignmentRules) -> ExchangePart | None:
    """The most alike of the parts long enough (`part_shortest_words`): a shorter one ("Hi") needs the voice."""
    long_enough = [candidate for candidate in candidates if candidate.part.word_count >= rules.part_shortest_words]
    return max(long_enough, key=lambda candidate: candidate.part.similarity, default=None)


def _is_new_part(
    part: DialogPart, segment_index: int, heard: list[tuple[int, tuple[int, int]]], rules: AlignmentRules
) -> bool:
    """Alike enough, after the spans heard before it, not saying again a span heard (its length is the chooser's)."""
    if not is_alike_part(part, rules):
        return False
    for heard_segment, (first_word, last_word) in heard:
        overlap = min(last_word, part.last_word) - max(first_word, part.first_word) + 1
        if overlap > 1:
            return False  # said again: a retake, or another dialog with the same words
        if heard_segment < segment_index and part.last_word < first_word:
            return False  # before a part heard earlier: not this dialog said in order
        if heard_segment > segment_index and part.first_word > last_word:
            return False
    return True


def _list_near_dialogs(
    sorted_anchors: Sequence[ExchangeAnchor], segment_index: int, dialog_count: int, rules: AlignmentRules
) -> range:
    """The dialogs of the anchors around the line, and `exchange_reach_dialogs` more on each side (none without
    anchors)."""
    before = [anchor for anchor in sorted_anchors if anchor.last_segment < segment_index]
    after = [anchor for anchor in sorted_anchors if anchor.first_segment > segment_index]
    if not before and not after:
        return range(0)
    first_dialog = (before[-1] if before else after[0]).first_dialog - rules.exchange_reach_dialogs
    last_dialog = (after[0] if after else before[-1]).last_dialog + rules.exchange_reach_dialogs
    return range(max(0, min(first_dialog, last_dialog)), min(dialog_count, max(first_dialog, last_dialog) + 1))


def _list_heard_spans(anchors: Sequence[ExchangeAnchor]) -> dict[int, list[tuple[int, tuple[int, int]]]]:
    """For each dialog linked to one line run: the span it says (the whole dialog when not known)."""
    heard_spans: dict[int, list[tuple[int, tuple[int, int]]]] = {}
    for anchor in anchors:
        if anchor.first_dialog == anchor.last_dialog and anchor.part is not None:
            heard_spans.setdefault(anchor.first_dialog, []).append((anchor.first_segment, anchor.part))
    return heard_spans
