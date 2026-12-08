"""When the script's sounds are heard in the finished episode: character sounds, sound design, indications.

Each sound is looked for between the dialogs around it in the script, linked in order (`transcript_alignment`): from
the end of the one before to the start of the one after (moved dialogs are never used: they are out of the order).

1. **Heard as a line.** A character's cry is often written by the speech to text ("Aaah !"): a short heard line in
   the window that the script does not have (added) is the sound, and stops being an added line.
2. **Listened for.** Else the silences of the window (no heard line) are scored by a `SoundScorer` (the sound models:
   how alike the sound's words and the audio are); the best window from `smallest_sound_score` is the sound.
3. **Guessed.** Else the sound is put in the window's first silence (or at its start), to check.

Several sounds in one window keep the script's order: each is looked for after the one before.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.sections import PlacementRules
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.transcript_alignment import IN_ORDER_STATUSES, AlignedLine, AlignmentStatus

# The sounds a short added line can be: a character's cries. Not an indication of no one: "(transition)" or "(en même
# temps que la réplique du gars)" took the lines heard near them on the samples.
_HEARD_AS_LINE_KINDS = (SubtitleKind.CHARACTER_SOUND,)


class PlacementStatus(Enum):
    """How a sound of the script was placed."""

    HEARD = "heard"  # written by the speech to text as a short line
    FOUND = "found"  # found in a silence by the sound models
    GUESSED = "guessed"  # put in the first silence: to check


@dataclass(frozen=True)
class PlacedSound:
    """A sound of the script and when it is heard.

    Attributes:
        item_order: The sound's `FinishScriptItem.order`.
        start_seconds, end_seconds: When it is heard.
        status: How it was placed.
        segment_index: The heard line it was written as (HEARD), else None.
        score: The sound models' score (FOUND), else 0.
    """

    item_order: int
    start_seconds: float
    end_seconds: float
    status: PlacementStatus
    segment_index: int | None = None
    score: float = 0.0


class SoundScorer(Protocol):
    """Listens to the finished episode for a sound."""

    def score_windows(self, start_seconds: float, end_seconds: float, sound_text: str) -> list[tuple[float, float]]:
        """(window start, score) of the windows of [start, end] for the sound written `sound_text` (French)."""
        ...


def place_sounds(
    items: Sequence[FinishScriptItem],
    aligned_lines: Sequence[AlignedLine],
    segments: Sequence[SubtitleSegment],
    scorer: SoundScorer | None,
    rules: PlacementRules,
    on_progress: Callable[[int, int], None] = lambda _done, _total: None,
    line_speakers: Mapping[int, str] | None = None,
) -> tuple[PlacedSound, ...]:
    """Every sound of `items` (not the dialogs) placed in the audio, in the script's order.

    `scorer` None: no listening (the sound models are not downloaded), only heard and guessed sounds. `line_speakers`:
    who says each line not in the script, from its voice: a cry heard as a line is never another character's."""
    sounds = [item for item in items if item.kind is not SubtitleKind.DIALOG]
    anchors = _list_anchors(aligned_lines)
    silences = _list_silences(segments, rules.shortest_silence_seconds)
    added_lines = [line for line in aligned_lines if line.status is AlignmentStatus.ADDED]
    used_segments: set[int] = set()
    placed: list[PlacedSound] = []
    for sound_index, sound in enumerate(sounds):
        window_start, window_end = _find_window(anchors, sound.order, rules)
        if placed and _find_window(anchors, sounds[sound_index - 1].order, rules) == (window_start, window_end):
            window_start = max(window_start, placed[-1].start_seconds + rules.sound_hop_seconds)
        context = _WindowContext(window_start, window_end, silences, rules)
        heard_lines = [
            line
            for line in added_lines
            if (line_speakers or {}).get(line.segment_indexes[0], sound.speaker) == sound.speaker
        ]
        placed.append(_place_sound(sound, context, heard_lines, segments, used_segments, scorer))
        on_progress(sound_index + 1, len(sounds))
    return tuple(placed)


@dataclass(frozen=True)
class _WindowContext:
    start_seconds: float
    end_seconds: float
    silences: list[tuple[float, float]]
    rules: PlacementRules

    def list_silences(self) -> list[tuple[float, float]]:
        """The silences inside the window, cut to it."""
        inside = []
        for silence_start, silence_end in self.silences:
            start_seconds, end_seconds = max(silence_start, self.start_seconds), min(silence_end, self.end_seconds)
            if end_seconds - start_seconds >= self.rules.shortest_silence_seconds:
                inside.append((start_seconds, end_seconds))
        return inside


def _place_sound(
    sound: FinishScriptItem,
    context: _WindowContext,
    added_lines: list[AlignedLine],
    segments: Sequence[SubtitleSegment],
    used_segments: set[int],
    scorer: SoundScorer | None,
) -> PlacedSound:
    if sound.kind in _HEARD_AS_LINE_KINDS:
        heard = _find_heard_line(sound, context, added_lines, segments, used_segments)
        if heard is not None:
            used_segments.add(heard.segment_index)
            return heard
    if scorer is not None and sound.sound_text:
        found = _listen_for_sound(sound, context, scorer)
        if found is not None:
            return found
    silences = context.list_silences()
    start_seconds = silences[0][0] if silences else context.start_seconds
    return PlacedSound(sound.order, start_seconds, start_seconds, PlacementStatus.GUESSED)


def _find_heard_line(
    sound: FinishScriptItem,
    context: _WindowContext,
    added_lines: list[AlignedLine],
    segments: Sequence[SubtitleSegment],
    used_segments: set[int],
) -> PlacedSound | None:
    """The first short added line of the window not taken by another sound."""
    for line in added_lines:
        segment_index = line.segment_indexes[0]
        is_inside = context.start_seconds <= line.start_seconds < context.end_seconds
        word_count = len(split_words(segments[segment_index].text))
        if is_inside and segment_index not in used_segments and word_count <= context.rules.interjection_largest_words:
            return PlacedSound(
                sound.order, line.start_seconds, line.end_seconds, PlacementStatus.HEARD, segment_index=segment_index
            )
    return None


def _listen_for_sound(sound: FinishScriptItem, context: _WindowContext, scorer: SoundScorer) -> PlacedSound | None:
    best_start, best_score = 0.0, context.rules.smallest_sound_score
    found = False
    for silence_start, silence_end in context.list_silences():
        for window_start, score in scorer.score_windows(silence_start, silence_end, sound.sound_text):
            if score >= best_score:
                best_start, best_score, found = window_start, score, True
    if not found:
        return None
    best_end = best_start + context.rules.sound_window_seconds
    return PlacedSound(sound.order, best_start, best_end, PlacementStatus.FOUND, score=best_score)


def _list_anchors(aligned_lines: Sequence[AlignedLine]) -> list[tuple[int, float, float]]:
    """(dialog order, start, end) of the dialogs linked in order, by order."""
    anchors = [
        (line.item_order, line.start_seconds, line.end_seconds)
        for line in aligned_lines
        if line.status in IN_ORDER_STATUSES and line.item_order is not None
    ]
    return sorted(anchors)


def _find_window(anchors: list[tuple[int, float, float]], order: int, rules: PlacementRules) -> tuple[float, float]:
    """From the end of the dialog before `order` to the start of the dialog after it, at most the window's length."""
    before = [anchor for anchor in anchors if anchor[0] < order]
    after = [anchor for anchor in anchors if anchor[0] > order]
    window_start = before[-1][2] if before else 0.0
    largest_end = window_start + rules.largest_window_seconds
    window_end = min(after[0][1], largest_end) if after else largest_end
    if window_end <= window_start:  # the dialogs around it overlap: right after the one before
        window_end = window_start + rules.sound_window_seconds
    return window_start, window_end


def _list_silences(segments: Sequence[SubtitleSegment], shortest_seconds: float) -> list[tuple[float, float]]:
    """The times between the heard lines (and after the last one, for a while): where only sounds are."""
    silences = []
    silence_start = 0.0
    for segment in sorted(segments, key=lambda segment: segment.start_seconds):
        if segment.start_seconds - silence_start >= shortest_seconds:
            silences.append((silence_start, segment.start_seconds))
        silence_start = max(silence_start, segment.end_seconds)
    silences.append((silence_start, float("inf")))
    return silences
