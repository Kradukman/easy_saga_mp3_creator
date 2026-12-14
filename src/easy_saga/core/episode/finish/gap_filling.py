"""The gaps between two dialogs heard in the script's order: the lines left there are the dialogs missing there.

Between two dialogs well linked (anchors: next to each other both in time and in the script's order), the heard lines
nothing took and the script's dialogs nothing took belong together: a dialog heard in bits, mixed with sounds and other
voices ("Yes !", "Ha ha !", a sound heard as words, "Bravo Satueur !" for Joris's "YES HAHA, bravo Ossatueur !").

In each gap, the missing dialogs, in the script's order, take groupings of the lines, in time order: a grouping is
lines from a start line, within `gap_largest_bundle_lines` lines, any of them skipped (a sound, a noise, the other
character), measured whole against the dialog (words, or letters when said alike). With the voices, a line clearly of
another character's voice is never in a dialog's grouping. The groupings of the best total win (each worth its
likeness less `match_floor`); the lines left stay added, the dialogs left stay not heard.

With the text model, a dialog may also be said in other words (a variation, as an improvisation in Rushes): a bundle
of the gap's lines in a row (the alignment's own bundles: line 1/3, 2/3, 3/3 combined) whose words are not alike
enough is that dialog when its meaning is closer to it than to the dialogs around by Rushes' `meaning_margin`
(`improvisation_detection.measure_meaning_margin`). A variation is worth its margin, less than any match by words.
The alignment shows a variation fairly alike by words as a match (misheard, not reworded).

When the search finds nothing in a gap that holds one dialog only (missing, or only a part of it heard there), the
voices may still tell: its lines said in its character's voice (one clearly, the others not clearly another's) are
that dialog, with the part already heard, when together they are `gap_voiced_smallest_similarity` alike: Vieille
dame's "AU SECOURS ! QUELQU'UN ! À L'AIDE !" heard as "Au secours!", "Qu'est-ce qu'il y a ?", "Allez !".
"""

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache

from easy_saga.core.common.configuration.sections import AlignmentRules
from easy_saga.core.common.model_protocols import TextsEmbedder
from easy_saga.core.episode.rushes.dialog_matching import measure_similarity
from easy_saga.core.episode.rushes.improvisation_detection import measure_meaning_margin

# The character a heard line's voice is (None: not known, or not sure).
LineVoice = Callable[[int], str | None]
# The last line of each bundle of heard lines from a first line that may say a dialog (first line, dialog).
BundleLister = Callable[[int, int], list[int]]


@dataclass(frozen=True)
class GapMeaning:
    """How a bundle is found to say a missing dialog in other words: the alignment's bundles, the text model, and
    Rushes' improvisation rule (its margin over the dialogs around, `neighbour_count` on each side)."""

    list_bundles: BundleLister
    embed_texts: TextsEmbedder
    smallest_margin: float
    neighbour_count: int


@dataclass(frozen=True)
class GapAnchor:
    """Heard lines [first_segment, last_segment] linked in order to the dialog at `dialog_index`."""

    first_segment: int
    last_segment: int
    dialog_index: int


@dataclass(frozen=True)
class GapLink:
    """A missing dialog (position) found in a gap, heard as these lines (in time order, some maybe skipped between);
    `meaning_margin`: set for a variation (said in other words), how much closer in meaning it is."""

    dialog_index: int
    segment_indexes: tuple[int, ...]
    similarity: float
    meaning_margin: float | None = None

    @property
    def is_variation(self) -> bool:
        """True when the lines say the dialog in other words (a variation), not its words."""
        return self.meaning_margin is not None


@dataclass(frozen=True)
class GapScript:
    """What the gaps are looked at with: the heard lines (text, words), the dialogs (text, speaker)."""

    segment_texts: Sequence[str]
    segment_words: Sequence[Sequence[str]]
    dialog_texts: Sequence[str]
    dialog_speakers: Sequence[str]


def fill_gaps(
    script: GapScript,
    anchors: Sequence[GapAnchor],
    used_segments: set[int],
    used_dialogs: set[int],
    rules: AlignmentRules,
    line_voice: LineVoice | None = None,
    part_lines: Mapping[int, tuple[int, ...]] | None = None,
    meaning: GapMeaning | None = None,
) -> list[GapLink]:
    """The missing dialogs found in the gaps between anchors (the lines and dialogs of `used_*` are taken already).

    `part_lines`: the lines of the dialogs only heard in parts so far (dialog → lines); a link found for one of them
    holds those lines too and replaces its parts. `meaning`: with it, the variations are found too."""
    if meaning is not None:
        meaning = replace(meaning, embed_texts=_remember_vectors(meaning.embed_texts))
    found = []
    sorted_anchors = sorted(anchors, key=lambda anchor: anchor.first_segment)
    for before, after in itertools.pairwise(sorted_anchors):
        if after.dialog_index > before.dialog_index:  # else not next to each other in the script's order
            gap = (before, after, used_segments, used_dialogs)
            found += _fill_gap(script, gap, rules, line_voice, part_lines or {}, meaning)
    return found


def _remember_vectors(embed_texts: TextsEmbedder) -> TextsEmbedder:
    """The same embedding, each text's vector computed once (the dialogs are compared again and again)."""
    vectors_by_text: dict[str, list[float]] = {}

    def embed_remembered(texts: list[str]) -> list[list[float]]:
        new_texts = list(dict.fromkeys(text for text in texts if text not in vectors_by_text))
        if new_texts:
            vectors_by_text.update(zip(new_texts, embed_texts(new_texts), strict=True))
        return [vectors_by_text[text] for text in texts]

    return embed_remembered


def _fill_gap(
    script: GapScript,
    gap: tuple[GapAnchor, GapAnchor, set[int], set[int]],
    rules: AlignmentRules,
    line_voice: LineVoice | None,
    part_lines: Mapping[int, tuple[int, ...]],
    meaning: GapMeaning | None,
) -> list[GapLink]:
    """The links found between two anchors (and the lines and dialogs taken already): by the search, else by the
    voices."""
    before, after, used_segments, used_dialogs = gap
    lines = [
        segment_index
        for segment_index in range(before.last_segment + 1, after.first_segment)
        if segment_index not in used_segments and script.segment_words[segment_index]
    ]
    dialogs = [index for index in range(before.dialog_index + 1, after.dialog_index) if index not in used_dialogs]
    if not lines or len(lines) > rules.gap_largest_lines or len(dialogs) > rules.gap_largest_dialogs:
        return []
    search = _GapSearch(script, lines, dialogs, rules, line_voice or (lambda _index: None), meaning)
    found = search.find_links() if dialogs else []
    if found or line_voice is None:
        return found
    partly_heard = [
        index
        for index in range(before.dialog_index + 1, after.dialog_index)
        if index in part_lines and all(before.last_segment < line < after.first_segment for line in part_lines[index])
    ]
    if len(dialogs) + len(partly_heard) != 1:
        return []
    voiced_link = _find_voiced_link(script, lines, (dialogs or partly_heard)[0], part_lines, rules, line_voice)
    return [voiced_link] if voiced_link is not None else []


def _find_voiced_link(
    script: GapScript,
    lines: list[int],
    dialog_index: int,
    part_lines: Mapping[int, tuple[int, ...]],
    rules: AlignmentRules,
    line_voice: LineVoice,
) -> GapLink | None:
    """The gap's only dialog heard as its lines in its character's voice (one at least clearly), with its parts."""
    speaker = script.dialog_speakers[dialog_index]
    voices = {line: line_voice(line) for line in lines}
    said_lines = [line for line in lines if voices[line] in (None, speaker)]
    if not speaker or not any(voices[line] == speaker for line in said_lines):
        return None
    segment_indexes = tuple(sorted({*said_lines, *part_lines.get(dialog_index, ())}))
    word_count = sum(len(script.segment_words[index]) for index in segment_indexes)
    heard_text = " ".join(script.segment_texts[index] for index in segment_indexes)
    similarity = measure_similarity(heard_text, script.dialog_texts[dialog_index])
    if word_count < rules.gap_smallest_words or similarity < rules.gap_voiced_smallest_similarity:
        return None
    return GapLink(dialog_index, segment_indexes, similarity)


class _GapSearch:
    """The best groupings of one gap's lines for its missing dialogs, both in order."""

    def __init__(
        self,
        script: GapScript,
        lines: list[int],
        dialogs: list[int],
        rules: AlignmentRules,
        line_voice: LineVoice,
        meaning: GapMeaning | None = None,
    ) -> None:
        self.script, self.lines, self.dialogs, self.rules, self.meaning = script, lines, dialogs, rules, meaning
        self.voices = {line: line_voice(line) for line in lines}
        self.best = cache(self._find_best)

    def find_links(self) -> list[GapLink]:
        """The best links of the gap's lines to its dialogs, both kept in order."""
        links = []
        line_position, dialog_position = 0, 0
        while line_position < len(self.lines) and dialog_position < len(self.dialogs):
            _score, step = self.best(line_position, dialog_position)
            if step == "line":
                line_position += 1
            elif step == "dialog":
                dialog_position += 1
            else:
                links.append(step)
                line_position = self.lines.index(step.segment_indexes[-1]) + 1
                dialog_position += 1
        return links

    def _find_best(self, line_position: int, dialog_position: int) -> tuple[float, object]:
        """The best total from these positions, and its first step: "line" (left), "dialog" (not heard), a link."""
        if line_position >= len(self.lines) or dialog_position >= len(self.dialogs):
            return 0.0, None
        options = [
            (self.best(line_position + 1, dialog_position)[0], "line"),
            (self.best(line_position, dialog_position + 1)[0], "dialog"),
        ]
        dialog_index = self.dialogs[dialog_position]
        links = [
            *self._list_groupings(line_position, dialog_index),
            *self._list_variations(line_position, dialog_index),
        ]
        for link in links:
            next_line_position = self.lines.index(link.segment_indexes[-1]) + 1
            # A variation is worth its meaning margin (0.08–0.2): less than any match by words (0.2 and more).
            worth = link.meaning_margin if link.is_variation else link.similarity - self.rules.match_floor
            options.append((worth + self.best(next_line_position, dialog_position + 1)[0], link))
        return max(options, key=lambda option: option[0])

    def _list_groupings(self, line_position: int, dialog_index: int) -> list[GapLink]:
        """The groupings from this line for the dialog, alike enough: the line, then any of the next ones."""
        window = self.lines[line_position : line_position + self.rules.gap_largest_bundle_lines]
        speaker = self.script.dialog_speakers[dialog_index]
        if not self._may_say(window[0], speaker):
            return []
        followers = [line for line in window[1:] if self._may_say(line, speaker)]
        groupings = []
        for chosen in range(1 << len(followers)):
            segment_indexes = (window[0], *(line for bit, line in enumerate(followers) if chosen >> bit & 1))
            link = self._measure(segment_indexes, dialog_index)
            if link is not None:
                groupings.append(link)
        return groupings

    def _list_variations(self, line_position: int, dialog_index: int) -> list[GapLink]:
        """The alignment's bundles from this line, made of the gap's lines of a voice that may say the dialog, that say
        it in other words."""
        if self.meaning is None:
            return []
        first_line, speaker = self.lines[line_position], self.script.dialog_speakers[dialog_index]
        variations = []
        for last_line in self.meaning.list_bundles(first_line, dialog_index):
            bundle = [index for index in range(first_line, last_line + 1) if self.script.segment_words[index]]
            if not all(index in self.voices and self._may_say(index, speaker) for index in bundle):
                break  # a line taken already, or of another voice: the longer bundles hold it too
            variation = self._measure_meaning(tuple(bundle), dialog_index)
            if variation is not None:
                variations.append(variation)
        return variations

    def _measure_meaning(self, segment_indexes: tuple[int, ...], dialog_index: int) -> GapLink | None:
        """A variation when the words are not alike enough but the meaning is (Rushes' improvisation rule)."""
        word_count = sum(len(self.script.segment_words[index]) for index in segment_indexes)
        heard_text = " ".join(self.script.segment_texts[index] for index in segment_indexes)
        similarity = measure_similarity(heard_text, self.script.dialog_texts[dialog_index])
        if word_count < self.rules.gap_smallest_words or similarity >= self.rules.smallest_similarity:
            return None  # alike by words: a grouping already
        margin = measure_meaning_margin(
            self.meaning.embed_texts, heard_text, self.script.dialog_texts, dialog_index, self.meaning.neighbour_count
        )
        if margin is None or margin < self.meaning.smallest_margin:
            return None
        return GapLink(dialog_index, segment_indexes, similarity, margin)

    def _may_say(self, line: int, speaker: str) -> bool:
        """Not clearly another character's voice."""
        voice = self.voices[line]
        return voice is None or not speaker or voice == speaker

    def _measure(self, segment_indexes: tuple[int, ...], dialog_index: int) -> GapLink | None:
        word_count = sum(len(self.script.segment_words[index]) for index in segment_indexes)
        if word_count < self.rules.gap_smallest_words:
            return None
        heard_text = " ".join(self.script.segment_texts[index] for index in segment_indexes)
        similarity = measure_similarity(heard_text, self.script.dialog_texts[dialog_index])
        if similarity < self.rules.smallest_similarity:
            return None
        return GapLink(dialog_index, segment_indexes, similarity)
