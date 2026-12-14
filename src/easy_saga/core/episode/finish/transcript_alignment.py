"""Link the lines heard in the finished episode (its speech to text) to the script's dialogs.

Unlike the rushes (many takes of each dialog, in any order), the finished episode says each dialog once, mostly in the
script's order; but parts of the script were moved, cut, or added at the recording. So:

1. **In order.** A best path through the heard lines and the dialogs, both in order (an alignment, as for two texts):
   a dialog takes one or more heard lines in a row (a dialog said as several sentences), or one heard line takes two
   dialogs (a quick exchange heard as one sentence); a heard line may be left (added at the recording), a dialog too
   (cut). A link is worth its likeness minus `match_floor`, so the path keeps the links that are clearly alike and
   prefers joining the sentences of one dialog to linking them to two. Only the dialogs that share rare words with a
   heard line (or follow its neighbours') are tried: the rest is left at once.
2. **Moved.** The heard lines left over are compared with the dialogs left over, best likeness first: a moved part.
   Short lines are never moved: "oui" could be any "oui".
3. **Exchanges and gaps.** Parts of dialogs said between other lines (`dialog_exchanges.py`); the dialogs missing
   between two linked in order, among the lines left there (`gap_filling.py`): heard in bits, by the voices, or said
   in other words (a variation, with the text model: VARIED).
4. **The rest.** Heard lines left: added (their own text, to check). Dialogs left: cut (shown, never in the SRT).

The likeness is the rushes' (`dialog_matching.measure_similarity`: words, or letters when said alike).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import AlignmentRules
from easy_saga.core.common.model_protocols import TextsEmbedder
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.finish.dialog_exchanges import ExchangeAnchor, PartChooser, find_exchange_parts
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.gap_filling import GapAnchor, GapMeaning, GapScript, LineVoice, fill_gaps
from easy_saga.core.episode.rushes.dialog_matching import measure_similarity
from easy_saga.core.episode.rushes.dialog_parts import find_dialog_part

# Given the lines linked before the exchanges and the dialogs (items), how a line's part is chosen.
PartChooserMaker = Callable[[tuple["AlignedLine", ...], list[FinishScriptItem]], PartChooser]
# Given the same, the character of each heard line's voice (for the gaps).
LineVoiceMaker = Callable[[tuple["AlignedLine", ...], list[FinishScriptItem]], LineVoice]


class AlignmentStatus(Enum):
    """How a heard line and a dialog were found to go together."""

    MATCHED = "matched"  # in the script's order
    VARIED = "varied"  # in the script's order, said in other words (a variation, found by its meaning)
    MOVED = "moved"  # elsewhere than in the script
    ADDED = "added"  # heard, not in the script
    REMOVED = "removed"  # in the script, not heard


# The statuses of a dialog heard in the script's order (its words, or other words).
IN_ORDER_STATUSES = frozenset({AlignmentStatus.MATCHED, AlignmentStatus.VARIED})


@dataclass(frozen=True)
class AlignedLine:
    """A heard line and its dialog, or one of them alone.

    Attributes:
        status: How they go together.
        item_order: The dialog's `FinishScriptItem.order` (None for an added line).
        segment_indexes: The heard lines it is made of, in order (none for a cut dialog).
        start_seconds, end_seconds: When it is heard; a cut dialog has the end of the line before it, both times.
        similarity: How alike the heard words and the dialog are (0 when one is missing).
        heard_text: What the speech to text heard ("" for a cut dialog).
        part: The span of the dialog's words it says (first, last), when the dialog is heard in several parts (an
            exchange: `dialog_exchanges.py`); None for the whole dialog.
    """

    status: AlignmentStatus
    item_order: int | None
    segment_indexes: tuple[int, ...]
    start_seconds: float
    end_seconds: float
    similarity: float = 0.0
    heard_text: str = ""
    part: tuple[int, int] | None = None


@dataclass(frozen=True)
class _Link:
    """Heard lines [first_segment, last_segment] linked to dialogs [first_dialog, last_dialog] (positions);
    `segment_indexes`: the lines it takes when not every line between (a grouping of a gap, sounds skipped)."""

    first_segment: int
    last_segment: int
    first_dialog: int
    last_dialog: int
    similarity: float
    part: tuple[int, int] | None = None
    segment_indexes: tuple[int, ...] | None = None
    is_variation: bool = False

    def list_segments(self) -> tuple[int, ...]:
        """The transcript segments of the link, in order."""
        return self.segment_indexes or tuple(range(self.first_segment, self.last_segment + 1))


def align_transcript(
    items: Sequence[FinishScriptItem],
    segments: Sequence[SubtitleSegment],
    rules: AlignmentRules,
    make_part_chooser: "PartChooserMaker | None" = None,
    make_line_voice: "LineVoiceMaker | None" = None,
    embed_texts: TextsEmbedder | None = None,
) -> tuple[AlignedLine, ...]:
    """Every heard line and every dialog of `items`, linked or not, in the order they are heard.

    A cut dialog comes right after the line heard before it in the script's order. `make_part_chooser`: given the
    lines linked before the exchanges and the dialogs, how a line's part is chosen (with the voices); None: the most
    alike part long enough. `make_line_voice`: the same way, each heard line's character from its voice, for the gaps
    (`gap_filling.py`); None: no voice known. `embed_texts`: the text model, for the variations (None: none)."""
    dialogs = [item for item in items if item.kind is SubtitleKind.DIALOG and split_words(item.spoken_text)]
    context = _AlignmentContext(dialogs, segments, rules)
    links_in_order = _find_links_in_order(context)
    moved_links = _find_moved_links(context, links_in_order)
    lines_so_far = _build_aligned_lines(context, links_in_order, moved_links)
    choose_part = make_part_chooser(lines_so_far, dialogs) if make_part_chooser is not None else None
    exchange_links = _find_exchange_links(context, [*links_in_order, *moved_links], choose_part)
    links_in_order = _with_part_spans(context, links_in_order, exchange_links)
    line_voice = make_line_voice(lines_so_far, dialogs) if make_line_voice is not None else None
    gap_links = _find_gap_links(context, links_in_order, moved_links, exchange_links, (line_voice, embed_texts))
    gap_dialogs = {link.first_dialog for link in gap_links}
    exchange_links = [link for link in exchange_links if link.first_dialog not in gap_dialogs]  # heard whole now
    return _build_aligned_lines(context, [*links_in_order, *exchange_links, *gap_links], moved_links)


class _AlignmentContext:
    """The words of the dialogs and heard lines, and the dialogs worth comparing with each heard line."""

    def __init__(
        self, dialogs: list[FinishScriptItem], segments: Sequence[SubtitleSegment], rules: AlignmentRules
    ) -> None:
        self.dialogs = dialogs
        self.segments = segments
        self.rules = rules
        self.dialog_words = [split_words(dialog.spoken_text) for dialog in dialogs]
        self.dialog_word_sets = [set(words) for words in self.dialog_words]
        self.segment_words = [split_words(segment.text) for segment in segments]
        self.word_candidates = _find_word_candidates(self.dialog_word_sets, self.segment_words, rules)
        self.candidates = _add_neighbour_candidates(self.word_candidates, len(dialogs), rules.neighbour_reach)

    def measure(self, first_segment: int, last_segment: int, first_dialog: int, last_dialog: int) -> float:
        """How alike the heard lines [first, last] combined and the dialogs are (`measure_lines`)."""
        return self.measure_lines(range(first_segment, last_segment + 1), first_dialog, last_dialog)

    def measure_lines(self, segment_indexes: Sequence[int], first_dialog: int, last_dialog: int) -> float:
        """How alike these heard lines combined and the dialogs are; 0 at once when too few of the heard words are the
        dialogs' (the full measure, letter by letter, is most of the alignment's time)."""
        heard_words = [word for index in segment_indexes for word in self.segment_words[index]]
        dialog_words = set().union(*self.dialog_word_sets[first_dialog : last_dialog + 1])
        shared_count = sum(1 for word in heard_words if word in dialog_words)
        if not heard_words or shared_count / len(heard_words) < self.rules.measured_smallest_shared_words:
            return 0.0
        heard_text = " ".join(self.segments[index].text for index in segment_indexes)
        dialog_text = " ".join(dialog.spoken_text for dialog in self.dialogs[first_dialog : last_dialog + 1])
        return measure_similarity(heard_text, dialog_text)

    def is_part_of(self, segment_index: int, first_dialog: int, last_dialog: int) -> bool:
        """Mostly made of the dialogs' words: a sentence of them."""
        words = self.segment_words[segment_index]
        if not words:
            return False
        dialog_words = set().union(*self.dialog_word_sets[first_dialog : last_dialog + 1])
        shared_count = sum(1 for word in words if word in dialog_words)
        return shared_count / len(words) >= self.rules.part_smallest_precision

    def pause_before(self, segment_index: int) -> float:
        """The silence between a segment and the one before it, in seconds."""
        return self.segments[segment_index].start_seconds - self.segments[segment_index - 1].end_seconds


def _find_word_candidates(
    dialog_word_sets: list[set[str]], segment_words: list[list[str]], rules: AlignmentRules
) -> list[list[int]]:
    """For each heard line, the dialogs sharing its rarest words (a word's weight: 1 / how many dialogs have it)."""
    dialogs_by_word: dict[str, list[int]] = {}
    for position, words in enumerate(dialog_word_sets):
        for word in words:
            dialogs_by_word.setdefault(word, []).append(position)
    largest_dialog_count = max(2, math.ceil(rules.common_word_share * len(dialog_word_sets)))
    candidates = []
    for words in segment_words:
        weights: dict[int, float] = {}
        for word in set(words):
            word_dialogs = dialogs_by_word.get(word, [])
            if len(word_dialogs) > largest_dialog_count:
                continue  # "je", "de": in too many dialogs to tell them apart
            for position in word_dialogs:
                weights[position] = weights.get(position, 0.0) + 1.0 / len(word_dialogs)
        best = sorted(weights, key=lambda position: -weights[position])[: rules.candidate_dialogs]
        candidates.append(sorted(best))
    return candidates


def _add_neighbour_candidates(word_candidates: list[list[int]], dialog_count: int, reach: int) -> list[set[int]]:
    """Also, for the `reach` lines after a line, its dialogs and the `reach` next ones, and before it, its dialogs and
    the `reach` previous ones: "Oui." or a name heard otherwise ("Karine !") shares no rare word, but it sits near
    lines that do, in the same dialog or the next ones."""
    candidates = [set(found) for found in word_candidates]
    for segment_index, found in enumerate(word_candidates):
        for position in found:
            for distance in range(1, reach + 1):
                _add_positions(
                    candidates, segment_index + distance, range(position, position + reach + 1), dialog_count
                )
                _add_positions(
                    candidates, segment_index - distance, range(position - reach, position + 1), dialog_count
                )
    return candidates


def _add_positions(candidates: list[set[int]], segment_index: int, positions: range, dialog_count: int) -> None:
    if 0 <= segment_index < len(candidates):
        candidates[segment_index].update(position for position in positions if 0 <= position < dialog_count)


def _find_links_in_order(context: _AlignmentContext) -> list[_Link]:
    """The best path through the heard lines and the dialogs, both in order (see the module)."""
    segment_count, dialog_count = len(context.segments), len(context.dialogs)
    scores = [[-math.inf] * (dialog_count + 1) for _ in range(segment_count + 1)]
    steps: list[list[tuple[int, int, _Link | None] | None]] = [
        [None] * (dialog_count + 1) for _ in range(segment_count + 1)
    ]
    scores[0][0] = 0.0
    for segment_index in range(segment_count + 1):
        for dialog_index in range(dialog_count + 1):
            score = scores[segment_index][dialog_index]
            if score == -math.inf:
                continue
            improve = _build_improver(scores, steps, segment_index, dialog_index)
            improve(segment_index + 1, dialog_index, score, None)  # a heard line not in the script
            improve(segment_index, dialog_index + 1, score, None)  # a dialog not heard
            for link in _list_possible_links(context, segment_index, dialog_index):
                improve(link.last_segment + 1, link.last_dialog + 1, score + _get_link_worth(context, link), link)
    return _follow_steps_back(steps, segment_count, dialog_count)


def _build_improver(
    scores: list[list[float]], steps: list[list], from_segment: int, from_dialog: int
) -> Callable[[int, int, float, "_Link | None"], None]:
    def improve(to_segment: int, to_dialog: int, score: float, link: _Link | None) -> None:
        if to_segment >= len(scores) or to_dialog >= len(scores[0]):
            return
        if score > scores[to_segment][to_dialog]:
            scores[to_segment][to_dialog] = score
            steps[to_segment][to_dialog] = (from_segment, from_dialog, link)

    return improve


def _get_link_worth(context: _AlignmentContext, link: _Link) -> float:
    return link.similarity - context.rules.match_floor


def _list_possible_links(context: _AlignmentContext, segment_index: int, dialog_index: int) -> list[_Link]:
    """Heard lines from `segment_index` linked to dialogs from `dialog_index`: several lines to one dialog, or one
    line to several dialogs; only alike enough ones."""
    if segment_index >= len(context.segments) or dialog_index not in context.candidates[segment_index]:
        return []
    links = _list_sentence_links(context, segment_index, dialog_index)
    largest_last_dialog = min(len(context.dialogs), dialog_index + context.rules.largest_dialogs_per_sentence) - 1
    for last_dialog in range(dialog_index + 1, largest_last_dialog + 1):
        if context.is_part_of(segment_index, dialog_index, last_dialog):
            links += _link_if_alike(context, segment_index, segment_index, dialog_index, last_dialog)
    return links


def _list_sentence_links(context: _AlignmentContext, segment_index: int, dialog_index: int) -> list[_Link]:
    """The bundles of heard lines from `segment_index` linked to the dialog: each bundle measured whole (line 1/3,
    2/3, 3/3 combined first: "Yes !" + "Ha ha !" + "Bravo Satueur !" is alike to "YES HAHA, bravo Ossatueur !" though
    the first two alone are not); the best path decides which bundle, if any, is worth it."""
    links = []
    for last_segment in _list_line_bundles(context, segment_index, dialog_index):
        similarity = context.measure(segment_index, last_segment, dialog_index, dialog_index)
        if similarity < context.rules.smallest_similarity:
            continue
        if _has_useful_other_lines(context, segment_index, last_segment, dialog_index, similarity):
            links.append(_Link(segment_index, last_segment, dialog_index, dialog_index, similarity))
    return links


def _has_useful_other_lines(
    context: _AlignmentContext, first_segment: int, last_segment: int, dialog_index: int, bundle_similarity: float
) -> bool:
    """The bundle's lines not mostly the dialog's words belong to it: the bundle is more alike with them than without
    them ("Ha ha !" in "Yes ! Ha ha ! Bravo Satueur !", said "YES HAHA"); not another character's line said between
    two parts of the dialog. True when it has none, or only such lines."""
    bundle = range(first_segment, last_segment + 1)
    own_lines = [index for index in bundle if context.is_part_of(index, dialog_index, dialog_index)]
    if len(own_lines) in (0, len(bundle)):
        return True
    return bundle_similarity > context.measure_lines(own_lines, dialog_index, dialog_index)


def _list_line_bundles(
    context: _AlignmentContext, first_segment: int, dialog_index: int, used_segments: frozenset[int] = frozenset()
) -> list[int]:
    """The last line of each bundle of heard lines from `first_segment` (one, two, three… in a row) that may say the
    dialog: each line at most `part_largest_pause_seconds` after the one before, at most `largest_parts` lines, at most
    `largest_other_word_parts` lines in a row not mostly the dialog's words (a name heard otherwise, "Ha ha !"), none
    already used, and not so long that it cannot be alike any more. No likeness decides here: the bundles are measured
    whole."""
    last_segments = []
    other_words_count = 0  # lines in a row not mostly the dialog's words
    heard_word_count = 0
    # The likeness 2 × shared / (heard + dialog) reaches `smallest_similarity` only while heard ≤ dialog × (2 / s − 1).
    largest_word_count = len(context.dialog_words[dialog_index]) * (2 / context.rules.smallest_similarity - 1)
    last_segment = first_segment
    while last_segment < len(context.segments) and last_segment - first_segment < context.rules.largest_parts:
        if last_segment in used_segments:
            break
        if (
            last_segment > first_segment
            and context.pause_before(last_segment) > context.rules.part_largest_pause_seconds
        ):
            break
        is_part = context.is_part_of(last_segment, dialog_index, dialog_index)
        other_words_count = 0 if is_part else other_words_count + 1
        if other_words_count > context.rules.largest_other_word_parts:
            break
        heard_word_count += len(context.segment_words[last_segment])
        if heard_word_count > largest_word_count:
            break
        last_segments.append(last_segment)
        last_segment += 1
    return last_segments


def _link_if_alike(
    context: _AlignmentContext, first_segment: int, last_segment: int, first_dialog: int, last_dialog: int
) -> list[_Link]:
    similarity = context.measure(first_segment, last_segment, first_dialog, last_dialog)
    if similarity < context.rules.smallest_similarity:
        return []
    return [_Link(first_segment, last_segment, first_dialog, last_dialog, similarity)]


def _follow_steps_back(steps: list[list], segment_count: int, dialog_count: int) -> list[_Link]:
    links = []
    segment_index, dialog_index = segment_count, dialog_count
    while (segment_index, dialog_index) != (0, 0):
        from_segment, from_dialog, link = steps[segment_index][dialog_index]
        if link is not None:
            links.append(link)
        segment_index, dialog_index = from_segment, from_dialog
    links.reverse()
    return links


def _find_moved_links(context: _AlignmentContext, links: list[_Link]) -> list[_Link]:
    """Heard lines left over linked to dialogs left over, best first: parts the finished episode moved."""
    used_segments = {index for link in links for index in range(link.first_segment, link.last_segment + 1)}
    used_dialogs = {index for link in links for index in range(link.first_dialog, link.last_dialog + 1)}
    proposals = []
    for first_segment in range(len(context.segments)):
        if first_segment in used_segments:
            continue
        for dialog_index in context.word_candidates[first_segment]:
            if dialog_index not in used_dialogs:
                proposals += _propose_moved_links(context, first_segment, dialog_index, used_segments)
    moved_links: list[_Link] = []
    for proposal in sorted(proposals, key=lambda link: -link.similarity):
        proposal_segments = set(range(proposal.first_segment, proposal.last_segment + 1))
        if proposal.first_dialog in used_dialogs or not proposal_segments.isdisjoint(used_segments):
            continue
        moved_links.append(proposal)
        used_dialogs.add(proposal.first_dialog)
        used_segments |= proposal_segments
    return moved_links


def _propose_moved_links(
    context: _AlignmentContext, first_segment: int, dialog_index: int, used_segments: set[int]
) -> list[_Link]:
    """The bundles of heard lines from `first_segment` (left over, in a row) linked to this dialog, each measured
    whole, alike and long enough."""
    proposals = []
    for last_segment in _list_line_bundles(context, first_segment, dialog_index, frozenset(used_segments)):
        word_count = sum(len(words) for words in context.segment_words[first_segment : last_segment + 1])
        similarity = context.measure(first_segment, last_segment, dialog_index, dialog_index)
        if similarity < context.rules.moved_smallest_similarity or word_count < context.rules.moved_shortest_words:
            continue
        if _has_useful_other_lines(context, first_segment, last_segment, dialog_index, similarity):
            proposals.append(_Link(first_segment, last_segment, dialog_index, dialog_index, similarity))
    return proposals


def _find_exchange_links(
    context: _AlignmentContext, links: list[_Link], choose_part: PartChooser | None
) -> list[_Link]:
    """The lines left that are parts of the dialogs near them (`dialog_exchanges.py`), as links of a part."""
    anchors = [
        ExchangeAnchor(
            link.first_segment, link.last_segment, link.first_dialog, link.last_dialog, _find_span(context, link)
        )
        for link in links
    ]
    dialog_speakers = [dialog.speaker for dialog in context.dialogs]
    exchange_parts = find_exchange_parts(
        context.segment_words, context.dialog_words, anchors, context.rules, choose_part, dialog_speakers
    )
    return [
        _Link(
            found.segment_index,
            found.segment_index,
            found.dialog_index,
            found.dialog_index,
            found.part.similarity,
            (found.part.first_word, found.part.last_word),
        )
        for found in exchange_parts
    ]


def _find_gap_links(
    context: _AlignmentContext,
    links_in_order: list[_Link],
    moved_links: list[_Link],
    exchange_links: list[_Link],
    helpers: tuple[LineVoice | None, TextsEmbedder | None],
) -> list[_Link]:
    """The dialogs missing between two dialogs linked in order, found among the lines left there (`gap_filling.py`),
    with the lines' voices and the text model when given; a dialog heard only in parts there may be found whole (its
    parts' links are then dropped by the caller)."""
    line_voice, embed_texts = helpers
    anchors = [
        GapAnchor(link.first_segment, link.last_segment, link.first_dialog)
        for link in links_in_order
        if link.first_dialog == link.last_dialog
    ]
    all_links = [*links_in_order, *moved_links, *exchange_links]
    dialogs_in_order = {index for link in links_in_order for index in range(link.first_dialog, link.last_dialog + 1)}
    part_lines: dict[int, tuple[int, ...]] = {}
    for link in exchange_links:
        if link.first_dialog not in dialogs_in_order:
            part_lines[link.first_dialog] = (*part_lines.get(link.first_dialog, ()), *link.list_segments())
    used_segments = {index for link in all_links for index in link.list_segments()}
    used_dialogs = {index for link in all_links for index in range(link.first_dialog, link.last_dialog + 1)}
    script = GapScript(
        [segment.text for segment in context.segments],
        context.segment_words,
        [dialog.spoken_text for dialog in context.dialogs],
        [dialog.speaker for dialog in context.dialogs],
    )
    meaning = _build_gap_meaning(context, frozenset(used_segments), embed_texts) if embed_texts is not None else None
    gap_links = fill_gaps(script, anchors, used_segments, used_dialogs, context.rules, line_voice, part_lines, meaning)
    return [
        _Link(
            found.segment_indexes[0],
            found.segment_indexes[-1],
            found.dialog_index,
            found.dialog_index,
            found.similarity,
            segment_indexes=found.segment_indexes,
            is_variation=found.is_variation,
        )
        for found in gap_links
    ]


def _build_gap_meaning(
    context: _AlignmentContext, used_segments: frozenset[int], embed_texts: TextsEmbedder
) -> GapMeaning:
    """The variations are looked for on the alignment's own bundles, by Rushes' improvisation rule."""
    improvisation_rules = get_configuration().rushes.improvisation
    return GapMeaning(
        lambda first_segment, dialog_index: _list_line_bundles(context, first_segment, dialog_index, used_segments),
        embed_texts,
        improvisation_rules.meaning_margin,
        improvisation_rules.meaning_neighbour_dialogs,
    )


def _with_part_spans(context: _AlignmentContext, links: list[_Link], exchange_links: list[_Link]) -> list[_Link]:
    """The links of one dialog that is also heard in other parts: each says its span."""
    dialogs_in_parts = {link.first_dialog for link in exchange_links}
    return [
        replace(link, part=_find_span(context, link))
        if link.first_dialog == link.last_dialog and link.first_dialog in dialogs_in_parts
        else link
        for link in links
    ]


def _find_span(context: _AlignmentContext, link: _Link) -> tuple[int, int] | None:
    """The span of its dialog a one-dialog link says (None for a line holding several dialogs)."""
    if link.part is not None or link.first_dialog != link.last_dialog:
        return link.part
    heard_words = [
        word for words in context.segment_words[link.first_segment : link.last_segment + 1] for word in words
    ]
    part = find_dialog_part(heard_words, context.dialog_words[link.first_dialog])
    return (part.first_word, part.last_word) if part is not None else None


def _build_aligned_lines(
    context: _AlignmentContext, links_in_order: list[_Link], moved_links: list[_Link]
) -> tuple[AlignedLine, ...]:
    """The links, the heard lines left and the dialogs left, in the order they are heard."""
    lines: list[AlignedLine] = []
    for link in links_in_order:
        lines += _build_linked_lines(context, link, AlignmentStatus.MATCHED)
    for link in moved_links:
        lines += _build_linked_lines(context, link, AlignmentStatus.MOVED)
    linked_segments = {index for line in lines for index in line.segment_indexes}
    for segment_index, segment in enumerate(context.segments):
        if segment_index not in linked_segments:
            lines.append(
                AlignedLine(
                    AlignmentStatus.ADDED,
                    None,
                    (segment_index,),
                    segment.start_seconds,
                    segment.end_seconds,
                    heard_text=segment.text,
                )
            )
    lines += _build_removed_lines(context, lines)
    lines.sort(key=lambda line: (line.start_seconds, line.end_seconds))
    return tuple(lines)


def _build_linked_lines(context: _AlignmentContext, link: _Link, status: AlignmentStatus) -> list[AlignedLine]:
    """One line per dialog of the link; a heard line holding several dialogs shares its time by their lengths."""
    if link.is_variation and link.similarity < context.rules.variation_largest_similarity:
        status = AlignmentStatus.VARIED  # reworded; fairly alike words were misheard: the script's text (MATCHED)
    segment_indexes = link.list_segments()
    linked_segments = [context.segments[index] for index in segment_indexes]
    heard_text = " ".join(segment.text for segment in linked_segments)
    dialogs = context.dialogs[link.first_dialog : link.last_dialog + 1]
    start_seconds, end_seconds = linked_segments[0].start_seconds, linked_segments[-1].end_seconds
    lengths = [len(dialog.spoken_text) for dialog in dialogs]
    lines = []
    for dialog, dialog_start, dialog_end in zip(
        dialogs, *_share_time(start_seconds, end_seconds, lengths), strict=True
    ):
        part = link.part if len(dialogs) == 1 else None
        lines.append(
            AlignedLine(
                status, dialog.order, segment_indexes, dialog_start, dialog_end, link.similarity, heard_text, part
            )
        )
    return lines


def _share_time(start_seconds: float, end_seconds: float, lengths: list[int]) -> tuple[list[float], list[float]]:
    """The starts and ends of parts lasting in proportion to `lengths`, one after the other."""
    total_length = sum(lengths) or 1
    starts, ends = [], []
    part_start = start_seconds
    for length in lengths:
        part_end = part_start + (end_seconds - start_seconds) * length / total_length
        starts.append(part_start)
        ends.append(part_end)
        part_start = part_end
    return starts, ends


def _build_removed_lines(context: _AlignmentContext, heard_lines: list[AlignedLine]) -> list[AlignedLine]:
    """The dialogs no line was linked to, each at the end of the last dialog before it that was heard in order."""
    ends_by_order = {line.item_order: line.end_seconds for line in heard_lines if line.status in IN_ORDER_STATUSES}
    removed_lines = []
    last_end_seconds = 0.0
    linked_orders = {line.item_order for line in heard_lines}
    for dialog in context.dialogs:
        if dialog.order in ends_by_order:
            last_end_seconds = ends_by_order[dialog.order]
        elif dialog.order not in linked_orders:
            removed_lines.append(
                AlignedLine(AlignmentStatus.REMOVED, dialog.order, (), last_end_seconds, last_end_seconds)
            )
    return removed_lines
