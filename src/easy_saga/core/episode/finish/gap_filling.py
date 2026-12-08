"""The gaps between two dialogs heard in the script's order: the lines left there are the dialogs missing there.

Between two dialogs well linked (anchors: next to each other both in time and in the script's order), the heard lines
nothing took and the script's dialogs nothing took belong together: a dialog heard in bits, mixed with sounds and other
voices ("Yes !", "Ha ha !", a sound heard as words, "Bravo Satueur !" for Joris's "YES HAHA, bravo Ossatueur !").

In each gap, the missing dialogs, in the script's order, take groupings of the lines, in time order: a grouping is
lines from a start line, within `gap_largest_bundle_lines` lines, any of them skipped (a sound, a noise, the other
character), measured whole against the dialog (words, or letters when said alike). With the voices, a line clearly of
another character's voice is never in a dialog's grouping. The groupings of the best total win (each worth its
likeness less `match_floor`); the lines left stay added, the dialogs left stay not heard.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache

from easy_saga.core.common.configuration.sections import AlignmentRules
from easy_saga.core.episode.rushes.dialog_matching import measure_similarity

# The character a heard line's voice is (None: not known, or not sure).
LineVoice = Callable[[int], str | None]


@dataclass(frozen=True)
class GapAnchor:
    """Heard lines [first_segment, last_segment] linked in order to the dialog at `dialog_index`."""

    first_segment: int
    last_segment: int
    dialog_index: int


@dataclass(frozen=True)
class GapLink:
    """A missing dialog (position) found in a gap, heard as these lines (in time order, some maybe skipped between)."""

    dialog_index: int
    segment_indexes: tuple[int, ...]
    similarity: float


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
) -> list[GapLink]:
    """The missing dialogs found in the gaps between anchors (the lines and dialogs of `used_*` are taken already)."""
    found = []
    sorted_anchors = sorted(anchors, key=lambda anchor: anchor.first_segment)
    for before, after in zip(sorted_anchors, sorted_anchors[1:]):
        if after.dialog_index <= before.dialog_index:
            continue  # not next to each other in the script's order
        lines = [
            segment_index
            for segment_index in range(before.last_segment + 1, after.first_segment)
            if segment_index not in used_segments and script.segment_words[segment_index]
        ]
        dialogs = [index for index in range(before.dialog_index + 1, after.dialog_index) if index not in used_dialogs]
        if not lines or not dialogs:
            continue
        if len(lines) > rules.gap_largest_lines or len(dialogs) > rules.gap_largest_dialogs:
            continue
        found += _GapSearch(script, lines, dialogs, rules, line_voice or (lambda _index: None)).find_links()
    return found


class _GapSearch:
    """The best groupings of one gap's lines for its missing dialogs, both in order."""

    def __init__(
        self,
        script: GapScript,
        lines: list[int],
        dialogs: list[int],
        rules: AlignmentRules,
        line_voice: LineVoice,
    ) -> None:
        self.script, self.lines, self.dialogs, self.rules = script, lines, dialogs, rules
        self.voices = {line: line_voice(line) for line in lines}
        self.best = cache(self._find_best)

    def find_links(self) -> list[GapLink]:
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
        for link in self._list_groupings(line_position, self.dialogs[dialog_position]):
            next_line_position = self.lines.index(link.segment_indexes[-1]) + 1
            worth = link.similarity - self.rules.match_floor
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
