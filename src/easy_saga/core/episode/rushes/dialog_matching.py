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
Each rush is linked twice when needed: once, then again without the characters a voice cannot be playing (another
actor's, or barely covered by it: `dialog_coverage.find_excluded_speakers`), so their clips find their real dialog
(Luc's "Et maintenant…" instead of Leia's "Et maintenant ?"). A clip whose only match is such a character keeps that
link, hidden, as an automatic Outtake.
"""

import difflib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    NO_MARKS,
    NOT_TAKE_KINDS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)
from easy_saga.core.episode.rushes.dialog_coverage import (
    ExcludedSpeakers,
    find_excluded_speakers,
    without_automatic_outtakes,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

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


def link_clips_to_dialogs(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    actor_ids_by_speaker: Mapping[str, str] | None = None,
) -> tuple[RushTranscript, ...]:
    """The transcripts with every clip's automatic link and kind made again (the user's ones kept).

    Args:
        actor_ids_by_speaker: The casting: the actor of each character ("" or missing when not cast).
    """
    matcher = _DialogMatcher(dialog_lines)
    casting = actor_ids_by_speaker or {}
    return tuple(_link_rush(transcript, matcher, dialog_lines, casting) for transcript in transcripts)


def _link_rush(
    transcript: RushTranscript,
    matcher: "_DialogMatcher",
    dialog_lines: tuple[DialogLine, ...],
    actor_ids_by_speaker: Mapping[str, str],
) -> RushTranscript:
    """Linked once, then again without the characters its voices cannot be playing, if there are any."""
    cleaned_transcript = without_automatic_outtakes(transcript)
    start_position = matcher.last_position
    linked_transcript = _link_transcript(cleaned_transcript, matcher)
    excluded_speakers = find_excluded_speakers(linked_transcript, dialog_lines, actor_ids_by_speaker)
    if not excluded_speakers:
        return linked_transcript
    matcher.last_position = start_position  # the same rush again, from where it started
    matcher.excluded_speakers = excluded_speakers
    relinked_transcript = _link_transcript(cleaned_transcript, matcher)
    matcher.excluded_speakers = {}
    return relinked_transcript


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


@dataclass(frozen=True)
class ScoredDialog:
    """A dialog compared with a clip: how alike they are, and the kind of take the clip would be (None: not one)."""

    dialog_line: DialogLine
    similarity: float
    take_kind: TakeKind | None


def score_clip(clip_text: str, dialog_lines: tuple[DialogLine, ...]) -> ScoredDialog | None:
    """The dialog of `dialog_lines` most like the clip (a few dialogs around its place: each one is compared)."""
    clip_words = normalize_words(clip_text)
    if not clip_words or not dialog_lines:
        return None
    matches = [
        _measure_words(clip_words, normalize_words(dialog_line.text), position)
        for position, dialog_line in enumerate(dialog_lines)
    ]
    best_match = max(matches, key=lambda clip_match: clip_match.best_similarity)
    return ScoredDialog(dialog_lines[best_match.position], best_match.best_similarity, _get_take_kind(best_match))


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
        self.excluded_speakers: ExcludedSpeakers = {}  # the characters each voice cannot be playing

    def find_best_match(
        self, clip_text: str, voice: int | None, is_exclusion_applied: bool = True
    ) -> _ClipMatch | None:
        """The best dialog for the clip, among the dialogs of the characters its voice may be playing."""
        clip_words = normalize_words(clip_text)
        if not clip_words:
            return None
        excluded = self.excluded_speakers.get(voice, frozenset()) if is_exclusion_applied else frozenset()
        candidates = [
            position
            for position in self._list_candidates(clip_words)
            if self.dialog_lines[position].speaker not in excluded
        ]
        matches = [self._measure(clip_words, position) for position in candidates]
        return max(matches, key=self._score, default=None)

    def is_excluded(self, position: int, voice: int | None) -> bool:
        return self.dialog_lines[position].speaker in self.excluded_speakers.get(voice, frozenset())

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
            _follow_cue(segments[row].text, clip_marks.voice, matcher)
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
    voice = all_marks[row].voice
    alone_match = matcher.find_best_match(segments[row].text, voice)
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
        joined_match = matcher.find_best_match(_join_segments(parts).text, voice)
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


def _follow_cue(clip_text: str, voice: int | None, matcher: _DialogMatcher) -> None:
    """An outtake that is a dialog read as a cue: the recording is at that dialog now."""
    clip_match = matcher.find_best_match(clip_text, voice)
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
    clip_match = matcher.find_best_match(clip_text, clip_marks.voice)
    take_kind = _get_take_kind(clip_match) if clip_match is not None else None
    if take_kind is None:
        clip_link = None
        excluded_match = _find_excluded_take(clip_text, clip_marks.voice, matcher)
        if excluded_match is not None:  # kept: it says why the clip is an outtake (or the user's kind makes it a take)
            dialog_line = matcher.dialog_lines[excluded_match.position]
            kind = clip_marks.kind if clip_marks.is_kind_set_by_user else TakeKind.OUTTAKE
            return replace(clip_marks, link=ClipLink(dialog_line.line_index, dialog_line.text), kind=kind)
    else:
        dialog_line = matcher.dialog_lines[clip_match.position]
        clip_link = ClipLink(dialog_line.line_index, dialog_line.text)
        matcher.last_position = clip_match.position
    return replace(
        clip_marks,
        link=clip_link,
        kind=clip_marks.kind if clip_marks.is_kind_set_by_user else take_kind,
    )


def _find_excluded_take(clip_text: str, voice: int | None, matcher: _DialogMatcher) -> _ClipMatch | None:
    """The clip's best match when it is a take of a character its voice cannot be playing (else None)."""
    if not matcher.excluded_speakers.get(voice):
        return None
    clip_match = matcher.find_best_match(clip_text, voice, is_exclusion_applied=False)
    if clip_match is None or _get_take_kind(clip_match) is None or not matcher.is_excluded(clip_match.position, voice):
        return None
    return clip_match


def _get_take_kind(clip_match: _ClipMatch) -> TakeKind | None:
    """Good take, bad take, or None (the clip is not a take of this dialog)."""
    if clip_match.is_good_in_words() or clip_match.is_said_alike():
        return TakeKind.GOOD
    is_made_of_dialog_words = clip_match.precision >= BAD_TAKE_PRECISION
    if is_made_of_dialog_words and clip_match.matched_word_count >= BAD_TAKE_SHORTEST_MATCH:
        return TakeKind.BAD
    return None
