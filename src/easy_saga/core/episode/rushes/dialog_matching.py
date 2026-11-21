"""Link the clips of the rushes to the script's dialogs, and tell good takes from bad ones.

The recording follows the script: clips are taken in recording order (the rushes in their order, then by time) and
each one is matched to a dialog near where the recording is (the last linked dialog for a retake, the next one,
or around them), so of three identical "Hello all", the one in its place wins. Dialogs far away are still found
through the words they share with the clip.

Texts are compared word by word, lower case, without accents or punctuation. For a clip and a dialog:
    similarity = how alike the two word lists are (difflib), from 0 to 1;
    coverage   = part of the dialog's words found in the clip;
    precision  = part of the clip's words found in the dialog.
A good take is similar and covers the dialog; a bad take is made of the dialog's words but stops short of it.
The user's links and kinds are never changed; the automatic ones are made again each time.
"""

import difflib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace

from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    resolve_clip_link,
)
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import list_line_types
from easy_saga.core.episode.script.script_overview import list_occurrences

GOOD_TAKE_SIMILARITY = 0.7
GOOD_TAKE_COVERAGE = 0.8
BAD_TAKE_PRECISION = 0.7
BAD_TAKE_SHORTEST_MATCH = 2  # words: a single common word ("oui") in a long dialog is not a take of it
# Dialogs looked at around the expected place, and dialogs sharing the most words with the clip, anywhere.
_NEARBY_DIALOGS = 25
_WORD_SHARING_DIALOGS = 10
# Score lost per dialog of distance from the expected place (capped): the place decides between equal texts.
_DISTANCE_PENALTY = 0.01
_LARGEST_DISTANCE_PENALTY = 0.3

_DIALOG_TYPES = set(list_line_types(lambda line_type: line_type.is_dialog))


@dataclass(frozen=True)
class DialogLine:
    """One speech of the script: consecutive dialog lines of the same character.

    Attributes:
        line_index: Its first script line (what a clip's link keeps).
        speaker: Who says it.
        scene_title: Its scene ("" before the first one).
        text: Everything said, the lines joined by a space.
    """

    line_index: int
    speaker: str
    scene_title: str
    text: str


@dataclass(frozen=True)
class _ClipMatch:
    position: int  # in the list of dialogs
    similarity: float
    coverage: float
    precision: float
    matched_word_count: int


def list_dialog_lines(analyzed_script: AnalyzedScript) -> tuple[DialogLine, ...]:
    """The script's speeches, in reading order."""
    dialog_lines: list[DialogLine] = []
    last_line_index = -2
    for occurrence in list_occurrences(analyzed_script, _DIALOG_TYPES):
        continues_speech = (
            dialog_lines
            and occurrence.line_index == last_line_index + 1
            and occurrence.speaker_name == dialog_lines[-1].speaker
        )
        is_same_line = bool(dialog_lines) and occurrence.line_index == last_line_index
        if continues_speech or is_same_line:
            dialog_lines[-1] = replace(dialog_lines[-1], text=f"{dialog_lines[-1].text} {occurrence.text}")
        else:
            dialog_lines.append(
                DialogLine(occurrence.line_index, occurrence.speaker_name, occurrence.scene_title, occurrence.text)
            )
        last_line_index = occurrence.line_index
    return tuple(dialog_lines)


def link_clips_to_dialogs(
    transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...]
) -> tuple[RushTranscript, ...]:
    """The transcripts with every clip's automatic link and kind made again (the user's ones kept)."""
    matcher = _DialogMatcher(dialog_lines)
    return tuple(_link_transcript(transcript, matcher) for transcript in transcripts)


ClipPlace = tuple[str, int]  # (rush path, row in its transcript)


def list_takes_by_dialog(
    transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...]
) -> dict[int, list[ClipPlace]]:
    """The clips linked to each dialog (by its first line index), in recording order."""
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    takes_by_dialog: dict[int, list[ClipPlace]] = {}
    for transcript in transcripts:
        for row, clip_marks in enumerate(transcript.clip_marks):
            if clip_marks.link is None:
                continue
            line_index = resolve_clip_link(clip_marks.link, dialog_texts)
            if line_index is not None:
                takes_by_dialog.setdefault(line_index, []).append((transcript.rush_path, row))
    return takes_by_dialog


def find_similar_clips(
    dialog_line: DialogLine, transcripts: tuple[RushTranscript, ...], smallest_similarity: float = 0.5
) -> list[tuple[str, int, float]]:
    """Clips whose text is close to `dialog_line` but not linked to it: (rush path, row, similarity), best first."""
    dialog_words = normalize_words(dialog_line.text)
    similar_clips = []
    for transcript in transcripts:
        for row, (segment, clip_marks) in enumerate(zip(transcript.segments, transcript.clip_marks)):
            if clip_marks.link is not None and clip_marks.link.line_index == dialog_line.line_index:
                continue
            similarity = difflib.SequenceMatcher(None, normalize_words(segment.text), dialog_words).ratio()
            if similarity >= smallest_similarity:
                similar_clips.append((transcript.rush_path, row, similarity))
    return sorted(similar_clips, key=lambda similar_clip: -similar_clip[2])


def normalize_words(text: str) -> list[str]:
    """Lower-case words without accents or punctuation ("Aïe, l'épée !" → ["aie", "l", "epee"])."""
    without_accents = "".join(
        character for character in unicodedata.normalize("NFKD", text) if not unicodedata.combining(character)
    )
    return re.findall(r"[a-z0-9]+", without_accents.lower())


class _DialogMatcher:
    """The script's dialogs, ready to be compared with clips; remembers where the recording is."""

    def __init__(self, dialog_lines: tuple[DialogLine, ...]) -> None:
        self.dialog_lines = dialog_lines
        self._dialog_words = [normalize_words(dialog_line.text) for dialog_line in dialog_lines]
        self._positions_by_word: dict[str, list[int]] = {}
        for position, words in enumerate(self._dialog_words):
            for word in set(words):
                self._positions_by_word.setdefault(word, []).append(position)
        self._positions_by_line_index = {
            dialog_line.line_index: position for position, dialog_line in enumerate(dialog_lines)
        }
        self.last_position = -1  # nothing recorded yet: the first dialog is expected

    def find_best_match(self, clip_text: str) -> _ClipMatch | None:
        clip_words = normalize_words(clip_text)
        if not clip_words:
            return None
        matches = [self._measure(clip_words, position) for position in self._list_candidates(clip_words)]
        return max(matches, key=self._score, default=None)

    def follow_link(self, clip_link: ClipLink) -> None:
        """A clip the user linked: the recording is there now."""
        if clip_link.line_index in self._positions_by_line_index:
            self.last_position = self._positions_by_line_index[clip_link.line_index]

    def _list_candidates(self, clip_words: list[str]) -> set[int]:
        nearby_start = max(0, self.last_position - _NEARBY_DIALOGS)
        nearby_end = min(len(self.dialog_lines), self.last_position + _NEARBY_DIALOGS + 1)
        shared_word_counts = Counter(
            position for word in set(clip_words) for position in self._positions_by_word.get(word, ())
        )
        word_sharing = [position for position, _count in shared_word_counts.most_common(_WORD_SHARING_DIALOGS)]
        return set(range(nearby_start, nearby_end)) | set(word_sharing)

    def _measure(self, clip_words: list[str], position: int) -> _ClipMatch:
        dialog_words = self._dialog_words[position]
        sequence_matcher = difflib.SequenceMatcher(None, clip_words, dialog_words, autojunk=False)
        matched_word_count = sum(block.size for block in sequence_matcher.get_matching_blocks())
        return _ClipMatch(
            position=position,
            similarity=sequence_matcher.ratio(),
            coverage=matched_word_count / len(dialog_words) if dialog_words else 0.0,
            precision=matched_word_count / len(clip_words),
            matched_word_count=matched_word_count,
        )

    def _score(self, clip_match: _ClipMatch) -> float:
        """Similarity, less a little per dialog away from the last one (a retake) or the next one."""
        if clip_match.position in (self.last_position, self.last_position + 1):
            distance = 0
        else:
            distance = abs(clip_match.position - (self.last_position + 1))
        return clip_match.similarity - min(distance * _DISTANCE_PENALTY, _LARGEST_DISTANCE_PENALTY)


def _link_transcript(transcript: RushTranscript, matcher: _DialogMatcher) -> RushTranscript:
    linked_marks = []
    for segment, clip_marks in zip(transcript.segments, transcript.clip_marks):
        if clip_marks.is_link_set_by_user:  # linked, or unlinked, by the user: kept as it is
            if clip_marks.link is not None:
                matcher.follow_link(clip_marks.link)
            linked_marks.append(clip_marks)
            continue
        linked_marks.append(_mark_clip(segment.text, clip_marks, matcher))
    return replace(transcript, clip_marks=tuple(linked_marks))


def _mark_clip(clip_text: str, clip_marks: ClipMarks, matcher: _DialogMatcher) -> ClipMarks:
    """The clip's automatic link and kind (its kind is kept if the user chose it)."""
    clip_match = matcher.find_best_match(clip_text)
    take_kind = _get_take_kind(clip_match) if clip_match is not None else None
    if take_kind is None:
        clip_link = None
    else:
        dialog_line = matcher.dialog_lines[clip_match.position]
        clip_link = ClipLink(dialog_line.line_index, dialog_line.text)
        matcher.last_position = clip_match.position
    return replace(
        clip_marks,
        link=clip_link,
        kind=clip_marks.kind if clip_marks.is_kind_set_by_user else take_kind,
    )


def _get_take_kind(clip_match: _ClipMatch) -> TakeKind | None:
    """Good take, bad take, or None (the clip is not a take of this dialog)."""
    if clip_match.similarity >= GOOD_TAKE_SIMILARITY and clip_match.coverage >= GOOD_TAKE_COVERAGE:
        return TakeKind.GOOD
    is_made_of_dialog_words = clip_match.precision >= BAD_TAKE_PRECISION
    if is_made_of_dialog_words and clip_match.matched_word_count >= BAD_TAKE_SHORTEST_MATCH:
        return TakeKind.BAD
    return None
