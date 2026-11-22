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
The same is measured on the letters (the words joined without spaces), because an actor's diction changes the words
the speech to text writes, not what is said: "hyperspace" for "hyper espace", "faudrait" for "faudra", "jedi" for
"jedis". A clip whose letters are almost the dialog's is said alike: a good take too, and its letters' similarity
is its similarity (`measure_similarity`); otherwise the words decide alone (two lines that differ by one word, or a
number, must stay apart).
A dialog said with short pauses comes as several clips: consecutive clips are joined into one when, together, they
are a good take of a dialog, more alike than the first alone, and each part follows the previous one in the dialog
(a retake starts the dialog again, so it is never joined to the take before it).
The user's links and kinds are never changed (and such clips never joined); the automatic ones are made again.
Outtakes (clips of a voice the user made outtakes) are never takes: not linked, not joined, not counted. One that
matches a dialog (the director reading another part as a cue) still tells where the recording is.
Clips of two different voices are never joined.
A rush records almost all the dialogs of its character(s): a character barely covered by a voice of the rush (or the
rush, before its voices are found) is a mistake of the linking, not a take (e.g. 1 of Han's 21 dialogs in Luc's
rush). Its clips get the automatic kind Outtake, their link kept (hidden), decided again at each linking.
"""

import difflib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    NO_MARKS,
    NOT_TAKE_KINDS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    SET_ASIDE_KINDS,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import list_line_types
from easy_saga.core.episode.script.script_overview import list_occurrences

GOOD_TAKE_SIMILARITY = 0.7
GOOD_TAKE_COVERAGE = 0.8
BAD_TAKE_PRECISION = 0.7
# Letters: "faudrait passer en hyperspace" for "faudra passer en hyper espace" is 0.96 / 0.97, "trois jedi" for
# "trois jedis" 0.95 / 0.90; short different words stay apart ("oui" / "ouais" 0.75, "non" / "nan" 0.67).
GOOD_TAKE_LETTER_SIMILARITY = 0.9
GOOD_TAKE_LETTER_COVERAGE = 0.9
BAD_TAKE_SHORTEST_MATCH = 2  # words: a single common word ("oui") in a long dialog is not a take of it
# A dialog said with pauses: clips this close are tried together (a breath, not a new take), a few at most.
JOIN_LARGEST_PAUSE_SECONDS = 1.5
JOIN_LARGEST_CLIP_COUNT = 3
JOIN_LARGEST_OVERLAP_WORDS = 1  # a part may repeat the previous part's last word, not more
# Dialogs looked at around the expected place, and dialogs sharing the most words with the clip, anywhere.
_NEARBY_DIALOGS = 25
_WORD_SHARING_DIALOGS = 10
# Score lost per dialog of distance from the expected place (capped): the place decides between equal texts.
_DISTANCE_PENALTY = 0.01
_LARGEST_DISTANCE_PENALTY = 0.3

# Under this share of a character's dialogs in a voice of a rush: the character is not recorded there (tuned on the
# example: the characters really recorded cover 43 % or more, the stray ones 17 % or less).
STRAY_DIALOG_COVERAGE = 0.25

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
class DialogCoverage:
    """How many of a character's dialogs a voice of a rush has takes of, of all its dialogs in the script."""

    covered: int
    total: int

    def is_stray(self) -> bool:
        return self.covered < STRAY_DIALOG_COVERAGE * self.total


@dataclass(frozen=True)
class _ClipMatch:
    position: int  # in the list of dialogs
    similarity: float
    coverage: float
    precision: float
    matched_word_count: int
    letter_similarity: float
    letter_coverage: float

    def is_good_in_words(self) -> bool:
        return self.similarity >= GOOD_TAKE_SIMILARITY and self.coverage >= GOOD_TAKE_COVERAGE

    def is_said_alike(self) -> bool:
        """Almost the dialog's letters: the same speech, written otherwise by the speech to text."""
        return (
            self.letter_similarity >= GOOD_TAKE_LETTER_SIMILARITY and self.letter_coverage >= GOOD_TAKE_LETTER_COVERAGE
        )

    @property
    def best_similarity(self) -> float:
        """The letters' similarity for a clip said alike but not a good take in words, else the words'."""
        if self.is_said_alike() and not self.is_good_in_words():
            return max(self.similarity, self.letter_similarity)
        return self.similarity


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
    return tuple(
        _set_aside_stray_takes(_link_transcript(_without_automatic_outtakes(transcript), matcher), dialog_lines)
        for transcript in transcripts
    )


CoverageKey = tuple[int | None, str]  # (voice, None before the voices are found; character)


def measure_dialog_coverage(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]
) -> dict[CoverageKey, DialogCoverage]:
    """For each voice of the rush and each character it is linked to: the character's dialogs it covers. Counted:
    the linked clips, the stray ones too, but not those the user set aside (by their kind, or their voice)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    dialog_totals = Counter(dialog_line.speaker for dialog_line in dialog_lines)
    covered_dialogs: dict[CoverageKey, set[int]] = {}
    for clip_marks in transcript.clip_marks:
        is_set_aside_by_user = clip_marks.is_kind_set_by_user and clip_marks.kind in SET_ASIDE_KINDS
        is_not_a_take = clip_marks.kind in NOT_TAKE_KINDS
        if (
            clip_marks.link is None
            or is_set_aside_by_user
            or is_not_a_take
            or clip_marks.voice in transcript.outtake_voices
        ):
            continue
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is not None:
            coverage_key = (clip_marks.voice, dialogs_by_index[line_index].speaker)
            covered_dialogs.setdefault(coverage_key, set()).add(line_index)
    return {
        coverage_key: DialogCoverage(len(line_indexes), dialog_totals[coverage_key[1]])
        for coverage_key, line_indexes in covered_dialogs.items()
    }


def _without_automatic_outtakes(transcript: RushTranscript) -> RushTranscript:
    """The stray clips of the last linking, back to no kind: they are decided again."""
    return replace(
        transcript,
        clip_marks=tuple(
            replace(clip_marks, kind=None)
            if clip_marks.kind in SET_ASIDE_KINDS and not clip_marks.is_kind_set_by_user
            else clip_marks
            for clip_marks in transcript.clip_marks
        ),
    )


def _set_aside_stray_takes(transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> RushTranscript:
    """The automatic takes of a character barely covered by their voice become outtakes (the user's marks stay)."""
    coverages = measure_dialog_coverage(transcript, dialog_lines)
    stray_keys = {coverage_key for coverage_key, coverage in coverages.items() if coverage.is_stray()}
    if not stray_keys:
        return transcript
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    checked_marks = []
    for row, clip_marks in enumerate(transcript.clip_marks):
        is_automatic_take = not (clip_marks.is_link_set_by_user or clip_marks.is_kind_set_by_user)
        line_index = resolve_clip_link(clip_marks.link, dialog_texts) if clip_marks.link is not None else None
        is_stray = (
            line_index is not None
            and not is_outtake(transcript, row)
            and (clip_marks.voice, dialogs_by_index[line_index].speaker) in stray_keys
        )
        checked_marks.append(
            replace(clip_marks, kind=TakeKind.OUTTAKE) if is_automatic_take and is_stray else clip_marks
        )
    return replace(transcript, clip_marks=tuple(checked_marks))


ClipPlace = tuple[str, int]  # (rush path, row in its transcript)


def list_takes_by_dialog(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    is_improvisation_included: bool = False,
) -> dict[int, list[ClipPlace]]:
    """The takes of each dialog (by its first line index), in recording order; with its improvisations when asked
    (they are linked to the dialog they follow, but never count as one of its takes)."""
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    takes_by_dialog: dict[int, list[ClipPlace]] = {}
    for transcript in transcripts:
        for row, clip_marks in enumerate(transcript.clip_marks):
            is_included_improvisation = is_improvisation_included and clip_marks.kind == TakeKind.IMPROVISATION
            if clip_marks.link is None or is_outtake(transcript, row):
                continue
            if clip_marks.kind in NOT_TAKE_KINDS and not is_included_improvisation:
                continue
            line_index = resolve_clip_link(clip_marks.link, dialog_texts)
            if line_index is not None:
                takes_by_dialog.setdefault(line_index, []).append((transcript.rush_path, row))
    return takes_by_dialog


def count_takes_by_speaker(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], voice: int | None = None
) -> list[tuple[str, int]]:
    """The characters of a rush (of one of its voices, when `voice` is given): the speakers of the dialogs its clips
    are linked to, with their number of takes, most takes first (then in the order they first speak in the rush)."""
    take_counts: dict[str, int] = {}
    for _row, speaker in _iter_takes(transcript, dialog_lines, voice):
        take_counts[speaker] = take_counts.get(speaker, 0) + 1
    return sorted(take_counts.items(), key=lambda speaker_count: -speaker_count[1])  # stable: first speech order


def list_take_rows(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], speaker: str, voice: int | None = None
) -> list[int]:
    """The rows of the clips that are takes of `speaker` (said by `voice`, when given), in order."""
    return [row for row, take_speaker in _iter_takes(transcript, dialog_lines, voice) if take_speaker == speaker]


def _iter_takes(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], voice: int | None
) -> Iterator[tuple[int, str]]:
    """Each take of the rush (a clip linked to a dialog still in the script, not an outtake): (row, its speaker)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    for row, clip_marks in enumerate(transcript.clip_marks):
        if clip_marks.link is None or clip_marks.kind in NOT_TAKE_KINDS or is_outtake(transcript, row):
            continue
        if voice is not None and clip_marks.voice != voice:
            continue
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is not None:
            yield row, dialogs_by_index[line_index].speaker


def find_similar_clips(
    dialog_line: DialogLine, transcripts: tuple[RushTranscript, ...], smallest_similarity: float = 0.5
) -> list[tuple[str, int, float]]:
    """Clips whose text is close to `dialog_line` but not linked to it: (rush path, row, similarity), best first."""
    similar_clips = []
    for transcript in transcripts:
        for row, (segment, clip_marks) in enumerate(zip(transcript.segments, transcript.clip_marks)):
            if clip_marks.link is not None and clip_marks.link.line_index == dialog_line.line_index:
                continue
            if is_outtake(transcript, row):
                continue
            similarity = measure_similarity(segment.text, dialog_line.text)
            if similarity >= smallest_similarity:
                similar_clips.append((transcript.rush_path, row, similarity))
    return sorted(similar_clips, key=lambda similar_clip: -similar_clip[2])


def measure_similarity(clip_text: str, dialog_text: str) -> float:
    """How alike a clip and a dialog are, from 0 to 1 (words, or letters when said alike: see the module)."""
    clip_words = normalize_words(clip_text)
    if not clip_words:
        return 0.0
    return _measure_words(clip_words, normalize_words(dialog_text), position=0).best_similarity


def normalize_words(text: str) -> list[str]:
    """Lower-case words without accents or punctuation ("Aïe, l'épée !" → ["aie", "l", "epee"])."""
    without_accents = "".join(
        character for character in unicodedata.normalize("NFKD", text) if not unicodedata.combining(character)
    )
    return re.findall(r"[a-z0-9]+", without_accents.lower())


def _join_letters(words: list[str]) -> str:
    """The words without spaces: "hyper espace" and "hyperspace" are said the same."""
    return "".join(words)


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

    def are_parts_in_order(self, parts: tuple[SubtitleSegment, ...], position: int) -> bool:
        """Each part matches the dialog after the previous part (a retake would start it again)."""
        dialog_words = self._dialog_words[position]
        previous_end = 0
        for part in parts:
            part_matcher = difflib.SequenceMatcher(None, normalize_words(part.text), dialog_words, autojunk=False)
            matching_blocks = [block for block in part_matcher.get_matching_blocks() if block.size]
            if not matching_blocks:
                return False
            if matching_blocks[0].b < previous_end - JOIN_LARGEST_OVERLAP_WORDS:
                return False
            previous_end = max(block.b + block.size for block in matching_blocks)
        return True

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
        return _measure_words(clip_words, self._dialog_words[position], position)

    def _score(self, clip_match: _ClipMatch) -> float:
        """Similarity, less a little per dialog away from the last one (a retake) or the next one."""
        if clip_match.position in (self.last_position, self.last_position + 1):
            distance = 0
        else:
            distance = abs(clip_match.position - (self.last_position + 1))
        return clip_match.best_similarity - min(distance * _DISTANCE_PENALTY, _LARGEST_DISTANCE_PENALTY)


def _measure_words(clip_words: list[str], dialog_words: list[str], position: int) -> _ClipMatch:
    """How a clip (at least one word) compares with the dialog at `position`, in words and in letters."""
    sequence_matcher = difflib.SequenceMatcher(None, clip_words, dialog_words, autojunk=False)
    matched_word_count = sum(block.size for block in sequence_matcher.get_matching_blocks())
    dialog_letters = _join_letters(dialog_words)
    letter_matcher = difflib.SequenceMatcher(None, _join_letters(clip_words), dialog_letters, autojunk=False)
    matched_letter_count = sum(block.size for block in letter_matcher.get_matching_blocks())
    return _ClipMatch(
        position=position,
        similarity=sequence_matcher.ratio(),
        coverage=matched_word_count / len(dialog_words) if dialog_words else 0.0,
        precision=matched_word_count / len(clip_words),
        matched_word_count=matched_word_count,
        letter_similarity=letter_matcher.ratio(),
        letter_coverage=matched_letter_count / len(dialog_letters) if dialog_letters else 0.0,
    )


def _link_transcript(transcript: RushTranscript, matcher: _DialogMatcher) -> RushTranscript:
    """The clips marked in order; the parts of a dialog said with pauses joined first."""
    segments, all_marks = transcript.segments, transcript.clip_marks
    linked_segments: list[SubtitleSegment] = []
    linked_marks: list[ClipMarks] = []
    row = 0
    while row < len(segments):
        clip_marks = all_marks[row]
        if is_outtake(transcript, row):  # never a take; the user's own marks wait in case the voice plays again
            _follow_cue(segments[row].text, matcher)
            linked_segments.append(segments[row])
            linked_marks.append(_without_automatic_marks(clip_marks))
            row += 1
            continue
        if clip_marks.is_link_set_by_user:  # linked, or unlinked, by the user: kept as it is
            if clip_marks.link is not None:
                matcher.follow_link(clip_marks.link)
            linked_segments.append(segments[row])
            linked_marks.append(clip_marks)
            row += 1
            continue
        joined_count = _count_clips_to_join(segments, all_marks, row, matcher)
        segment = _join_segments(segments[row : row + joined_count])
        linked_segments.append(segment)
        joined_marks = (
            clip_marks
            if joined_count == 1
            else replace(NO_MARKS, is_kept_apart=clip_marks.is_kept_apart, voice=clip_marks.voice)
        )
        linked_marks.append(_mark_clip(segment.text, joined_marks, matcher))
        row += joined_count
    return replace(transcript, segments=tuple(linked_segments), clip_marks=tuple(linked_marks))


def _count_clips_to_join(
    segments: tuple[SubtitleSegment, ...], all_marks: tuple[ClipMarks, ...], row: int, matcher: _DialogMatcher
) -> int:
    """How many clips from `row` are one dialog said with pauses (1: the clip alone)."""
    if all_marks[row].is_kind_set_by_user:
        return 1
    alone_match = matcher.find_best_match(segments[row].text)
    if alone_match is not None and alone_match.coverage >= 1.0 and _get_take_kind(alone_match) == TakeKind.GOOD:
        return 1  # the whole dialog already: nothing to join (and no time spent on it)
    alone_similarity = alone_match.best_similarity if alone_match is not None else 0.0
    joined_count = 1
    for clip_count in range(2, JOIN_LARGEST_CLIP_COUNT + 1):
        last_row = row + clip_count - 1
        if last_row >= len(segments) or _is_user_marked(all_marks[last_row]) or all_marks[last_row].is_kept_apart:
            break
        if all_marks[last_row].voice != all_marks[row].voice:  # another voice (an outtake, or another actor)
            break
        if segments[last_row].start_seconds - segments[last_row - 1].end_seconds > JOIN_LARGEST_PAUSE_SECONDS:
            break
        parts = segments[row : last_row + 1]
        joined_match = matcher.find_best_match(_join_segments(parts).text)
        if joined_match is None or _get_take_kind(joined_match) != TakeKind.GOOD:
            continue
        if joined_match.best_similarity > alone_similarity and matcher.are_parts_in_order(parts, joined_match.position):
            joined_count = clip_count
    return joined_count


def _join_segments(segments: tuple[SubtitleSegment, ...]) -> SubtitleSegment:
    if len(segments) == 1:
        return segments[0]
    joined_text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
    return SubtitleSegment(segments[0].start_seconds, segments[-1].end_seconds, joined_text)


def _follow_cue(clip_text: str, matcher: _DialogMatcher) -> None:
    """An outtake that is a dialog read as a cue: the recording is at that dialog now."""
    clip_match = matcher.find_best_match(clip_text)
    if clip_match is not None and _get_take_kind(clip_match) is not None:
        matcher.last_position = clip_match.position


def _without_automatic_marks(clip_marks: ClipMarks) -> ClipMarks:
    return replace(
        clip_marks,
        link=clip_marks.link if clip_marks.is_link_set_by_user else None,
        kind=clip_marks.kind if clip_marks.is_kind_set_by_user else None,
    )


def _is_user_marked(clip_marks: ClipMarks) -> bool:
    return clip_marks.is_link_set_by_user or clip_marks.is_kind_set_by_user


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
    if clip_match.is_good_in_words() or clip_match.is_said_alike():
        return TakeKind.GOOD
    is_made_of_dialog_words = clip_match.precision >= BAD_TAKE_PRECISION
    if is_made_of_dialog_words and clip_match.matched_word_count >= BAD_TAKE_SHORTEST_MATCH:
        return TakeKind.BAD
    return None
