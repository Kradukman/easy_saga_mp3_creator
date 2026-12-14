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
The same is measured on the letters (the words joined without spaces, each without its silent ending), because an
actor's diction changes the words the speech to text writes, not what is said: "hyperspace" for "hyper espace",
"faudrait" for "faudra", "jedi" for "jedis", "eh bien, viens" for "et bien, vient". A clip whose letters are almost
the dialog's is said alike (`MatchingSettings.said_alike_letter_similarity`, a setting): a good take too, and its
letters' similarity is its similarity (`measure_similarity`); otherwise the words decide alone (two lines that
differ by one word, or a number, must stay apart).
A dialog said with pauses comes as several clips of one voice: they are joined into one (from the first part's start
to the last part's end) when, together, they are a good take of a dialog and each part follows the previous one in
the dialog (a retake starts the dialog again, so it is never joined to the take before it). Two cases:
    a breath: the next clip, at most `join_largest_pause_seconds` later, more alike than the first alone;
    partial takes: the next clips of the same voice (another voice's clips in between, a director's cue, are passed
    over and stay inside the joined clip), at most `MatchingSettings.partial_take_largest_pause_seconds` apart,
    none a good take alone, and together more alike than each one alone.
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
import itertools
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import forget_on_change, get_configuration
from easy_saga.core.common.configuration.sections import MatchingRules
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.rushes.dialog_coverage import (
    ExcludedSpeakers,
    VoiceCharacters,
    find_excluded_speakers,
    find_voice_characters,
    without_automatic_outtakes,
)
from easy_saga.core.episode.rushes.dialog_parts import (
    DialogPart,
    are_parts_in_order,
    find_dialog_part,
    find_sentence_ends,
    is_on_sentences,
)
from easy_saga.core.episode.rushes.rush_transcript import (
    NO_MARKS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    is_outtake,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# Final letters not heard in French ("vient" / "viens", "et" / "eh", "jedis" / "jedi"): left out of the letters.
_SILENT_ENDING = re.compile(r"[stxzdh]+$")

_SIMILARITY_MEMO_SIZE = 20_000  # (clip, dialog) pairs remembered: every take of a big episode, several times over


@dataclass(frozen=True)
class MatchingSettings:
    """What the user may adjust in the linking (Tools > Rush analysis…).

    Attributes:
        partial_take_largest_pause_seconds: The longest pause between two partial takes joined into one.
        said_alike_letter_similarity: The letters' similarity from which a clip is said alike (a good take).
    """

    partial_take_largest_pause_seconds: float = field(
        default_factory=lambda: _get_rules().partial_take_largest_pause_seconds
    )
    said_alike_letter_similarity: float = field(default_factory=lambda: _get_rules().said_alike_letter_similarity)


@dataclass(frozen=True)
class _ClipMatch:
    position: int  # in the list of dialogs
    similarity: float
    coverage: float
    precision: float
    matched_word_count: int
    letter_similarity: float
    letter_coverage: float
    said_alike_letter_similarity: float  # the setting, from which the letters say "said alike"
    part: DialogPart | None = None  # the part of the dialog it says, when it says only a part (the linking's)
    is_part_on_sentences: bool = False  # the part is whole sentences of the dialog (not a take stopped in one)

    def is_whole_take(self) -> bool:
        """The whole dialog, said well (in words, or said alike)."""
        return self.is_good_in_words() or self.is_said_alike()

    def is_good_part(self) -> bool:
        """A part of the dialog said well, as a whole take is but on its span (whole sentences or clauses), and long
        enough: "T'es mort" for "t'es tellement mort" misses a word (a variation, maybe an improvisation)."""
        rules = _get_rules()
        if self.part is None or not self.is_part_on_sentences or self.part.word_count < rules.part_shortest_words:
            return False
        is_said_well = (
            self.part.similarity >= rules.good_take_similarity and self.part.coverage >= rules.good_take_coverage
        )
        return is_said_well and self.part.precision >= rules.part_smallest_precision

    @property
    def ranking_similarity(self) -> float:
        """What the linking compares the dialogs by: a part said well competes by its likeness to its span."""
        if self.is_good_part():
            return max(self.best_similarity, self.part.similarity - _get_rules().part_score_penalty)
        return self.best_similarity

    def is_good_in_words(self) -> bool:
        """True when the clip says the dialog's words well enough to be a good take."""
        return self.similarity >= _get_rules().good_take_similarity and self.coverage >= _get_rules().good_take_coverage

    def is_said_alike(self) -> bool:
        """Almost the dialog's letters: the same speech, written otherwise by the speech to text."""
        return (
            self.letter_similarity >= self.said_alike_letter_similarity
            and self.letter_coverage >= _get_rules().good_take_letter_coverage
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
    settings: MatchingSettings | None = None,
) -> tuple[RushTranscript, ...]:
    """The transcripts with every clip's automatic link and kind made again (the user's ones kept).

    Args:
        actor_ids_by_speaker: The casting: the actor of each character ("" or missing when not cast).
        settings: The user's pause between partial takes and sound-alike threshold.
    """
    matcher = _DialogMatcher(dialog_lines, settings or MatchingSettings())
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
    known_speakers = find_voice_characters(linked_transcript, dialog_lines, actor_ids_by_speaker)
    if not excluded_speakers and not known_speakers:
        return linked_transcript
    matcher.last_position = start_position  # the same rush again, from where it started
    matcher.excluded_speakers, matcher.known_speakers = excluded_speakers, known_speakers
    relinked_transcript = _link_transcript(cleaned_transcript, matcher)
    matcher.excluded_speakers, matcher.known_speakers = {}, {}
    return relinked_transcript


def find_similar_clips(
    dialog_line: DialogLine,
    transcripts: tuple[RushTranscript, ...],
    smallest_similarity: float | None = None,
    settings: MatchingSettings | None = None,
) -> list[tuple[str, int, float]]:
    """Clips whose text is close to `dialog_line` but not linked to it: (rush path, row, similarity), best first
    (`smallest_similarity`: the configuration's when None)."""
    if smallest_similarity is None:
        smallest_similarity = _get_rules().similar_clip_smallest_similarity
    similar_clips = []
    for transcript in transcripts:
        for row, (segment, clip_marks) in enumerate(zip(transcript.segments, transcript.clip_marks, strict=True)):
            if clip_marks.link is not None and clip_marks.link.line_index == dialog_line.line_index:
                continue
            if is_outtake(transcript, row):
                continue
            similarity = measure_similarity(segment.text, dialog_line.text, settings)
            if similarity >= smallest_similarity:
                similar_clips.append((transcript.rush_path, row, similarity))
    return sorted(similar_clips, key=lambda similar_clip: -similar_clip[2])


@dataclass(frozen=True)
class ScoredDialog:
    """A dialog compared with a clip: how alike they are, and the kind of take the clip would be (None: not one)."""

    dialog_line: DialogLine
    similarity: float
    take_kind: TakeKind | None


def score_clip(
    clip_text: str, dialog_lines: tuple[DialogLine, ...], settings: MatchingSettings | None = None
) -> ScoredDialog | None:
    """The dialog of `dialog_lines` most like the clip (a few dialogs around its place: each one is compared)."""
    clip_words = normalize_words(clip_text)
    if not clip_words or not dialog_lines:
        return None
    settings = settings or MatchingSettings()
    matches = [
        _measure_words(clip_words, normalize_words(dialog_line.text), position, settings)
        for position, dialog_line in enumerate(dialog_lines)
    ]
    best_match = max(matches, key=lambda clip_match: clip_match.best_similarity)
    return ScoredDialog(dialog_lines[best_match.position], best_match.best_similarity, _get_take_kind(best_match))


@forget_on_change
@lru_cache(maxsize=_SIMILARITY_MEMO_SIZE)
def measure_similarity(clip_text: str, dialog_text: str, settings: MatchingSettings | None = None) -> float:
    """How alike a clip and a dialog are, from 0 to 1 (words, or letters when said alike: see the module).
    Remembered for the session: the Takes and Rushes tabs ask the same pairs at each refresh."""
    clip_words = normalize_words(clip_text)
    if not clip_words:
        return 0.0
    return _measure_words(clip_words, normalize_words(dialog_text), 0, settings or MatchingSettings()).best_similarity


def normalize_words(text: str) -> list[str]:
    """Lower-case words without accents, ligatures or punctuation ("Aïe, l'épée !" → ["aie", "l", "epee"], "cœur"
    → ["coeur"])."""
    return split_words(text)


def _join_sounds(words: list[str]) -> str:
    """The words as said: without spaces ("hyper espace" and "hyperspace" are said the same), each without its
    silent ending ("vient" and "viens" too); a word that is only such letters ("h") is kept."""
    return "".join(_SILENT_ENDING.sub("", word) or word for word in words)


class _DialogMatcher:
    """The script's dialogs, ready to be compared with clips; remembers where the recording is."""

    def __init__(self, dialog_lines: tuple[DialogLine, ...], settings: MatchingSettings) -> None:
        self.dialog_lines = dialog_lines
        self.settings = settings
        self._dialog_words = [normalize_words(dialog_line.text) for dialog_line in dialog_lines]
        self._positions_by_word: dict[str, list[int]] = {}
        for position, words in enumerate(self._dialog_words):
            for word in set(words):
                self._positions_by_word.setdefault(word, []).append(position)
        self._sentence_ends = [find_sentence_ends(dialog_line.text) for dialog_line in dialog_lines]
        self._positions_by_line_index = {
            dialog_line.line_index: position for position, dialog_line in enumerate(dialog_lines)
        }
        self.last_position = -1  # nothing recorded yet: the first dialog is expected
        self.excluded_speakers: ExcludedSpeakers = {}  # the characters each voice cannot be playing
        self.known_speakers: VoiceCharacters = {}  # the characters each voice plays (after a first linking)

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
        return max(matches, key=lambda clip_match: self._score(clip_match, voice), default=None)

    def is_excluded(self, position: int, voice: int | None) -> bool:
        """True when the dialog's speaker is excluded for that voice."""
        return self.dialog_lines[position].speaker in self.excluded_speakers.get(voice, frozenset())

    def are_parts_in_order(self, parts: tuple[SubtitleSegment, ...], position: int) -> bool:
        """Each part matches the dialog after the previous part (a retake would start it again)."""
        dialog_parts = [find_dialog_part(normalize_words(part.text), self._dialog_words[position]) for part in parts]
        if any(dialog_part is None for dialog_part in dialog_parts):
            return False
        return are_parts_in_order(dialog_parts, _get_rules().join_largest_overlap_words)

    def follow_link(self, clip_link: ClipLink) -> None:
        """A clip the user linked: the recording is there now."""
        if clip_link.line_index in self._positions_by_line_index:
            self.last_position = self._positions_by_line_index[clip_link.line_index]

    def _list_candidates(self, clip_words: list[str]) -> set[int]:
        nearby_start = max(0, self.last_position - _get_rules().nearby_dialogs)
        nearby_end = min(len(self.dialog_lines), self.last_position + _get_rules().nearby_dialogs + 1)
        shared_word_counts = Counter(
            position for word in set(clip_words) for position in self._positions_by_word.get(word, ())
        )
        word_sharing = [
            position for position, _count in shared_word_counts.most_common(_get_rules().word_sharing_dialogs)
        ]
        return set(range(nearby_start, nearby_end)) | set(word_sharing)

    def _measure(self, clip_words: list[str], position: int) -> _ClipMatch:
        """The clip against a dialog; when it says less than the dialog, the part it says (`dialog_parts.py`)."""
        dialog_words = self._dialog_words[position]
        clip_match = _measure_words(clip_words, dialog_words, position, self.settings)
        if clip_match.coverage >= 1.0 or not clip_match.matched_word_count:
            return clip_match
        part = find_dialog_part(clip_words, dialog_words)
        if part is None or part.word_count == len(dialog_words):
            return clip_match
        return replace(clip_match, part=part, is_part_on_sentences=is_on_sentences(part, self._sentence_ends[position]))

    def _score(self, clip_match: _ClipMatch, voice: int | None = None) -> float:
        """Similarity, less a little per dialog away from the last one (a retake) or the next one; a little more for
        a dialog of a character the voice plays."""
        if clip_match.position in (self.last_position, self.last_position + 1):
            distance = 0
        else:
            distance = abs(clip_match.position - (self.last_position + 1))
        distance_penalty = min(distance * _get_rules().distance_penalty, _get_rules().largest_distance_penalty)
        voice_bonus = _get_rules().known_voice_bonus if self.is_voice_character(clip_match.position, voice) else 0.0
        return clip_match.ranking_similarity - distance_penalty + voice_bonus

    def is_voice_character(self, position: int, voice: int | None) -> bool:
        """The dialog's character is one the voice plays (known after a first linking)."""
        return self.dialog_lines[position].speaker in self.known_speakers.get(voice, ())

    def is_expected_place(self, position: int) -> bool:
        """True when the dialog is the last one linked or the next: where the recording is expected to be."""
        return position in (self.last_position, self.last_position + 1)


def _measure_words(
    clip_words: list[str], dialog_words: list[str], position: int, settings: MatchingSettings
) -> _ClipMatch:
    """How a clip (at least one word) compares with the dialog at `position`, in words and in letters."""
    sequence_matcher = difflib.SequenceMatcher(None, clip_words, dialog_words, autojunk=False)
    matched_word_count = sum(block.size for block in sequence_matcher.get_matching_blocks())
    dialog_letters = _join_sounds(dialog_words)
    letter_matcher = difflib.SequenceMatcher(None, _join_sounds(clip_words), dialog_letters, autojunk=False)
    matched_letter_count = sum(block.size for block in letter_matcher.get_matching_blocks())
    return _ClipMatch(
        position=position,
        similarity=sequence_matcher.ratio(),
        coverage=matched_word_count / len(dialog_words) if dialog_words else 0.0,
        precision=matched_word_count / len(clip_words),
        matched_word_count=matched_word_count,
        letter_similarity=letter_matcher.ratio(),
        letter_coverage=matched_letter_count / len(dialog_letters) if dialog_letters else 0.0,
        said_alike_letter_similarity=settings.said_alike_letter_similarity,
    )


def _link_transcript(transcript: RushTranscript, matcher: _DialogMatcher) -> RushTranscript:
    """The clips marked in order; the parts of a dialog said with pauses joined first (at the first part's place:
    another voice's clips between the parts come after it)."""
    segments, all_marks = transcript.segments, transcript.clip_marks
    linked_segments: list[SubtitleSegment] = []
    linked_marks: list[ClipMarks] = []
    joined_rows: set[int] = set()
    for row, clip_marks in enumerate(all_marks):
        if row in joined_rows:
            continue
        if is_outtake(transcript, row):  # never a take; the user's own marks wait in case the voice plays again
            _follow_cue(segments[row].text, clip_marks.voice, matcher)
            linked_segments.append(segments[row])
            linked_marks.append(_without_automatic_marks(clip_marks))
            continue
        if clip_marks.is_link_set_by_user:  # linked, or unlinked, by the user: kept as it is
            if clip_marks.link is not None:
                matcher.follow_link(clip_marks.link)
            linked_segments.append(segments[row])
            linked_marks.append(clip_marks)
            continue
        rows_to_join = _find_rows_to_join(transcript, row, matcher)
        joined_rows.update(rows_to_join)
        segment = _join_segments(tuple(segments[joined_row] for joined_row in rows_to_join))
        linked_segments.append(segment)
        joined_marks = (
            clip_marks
            if len(rows_to_join) == 1
            else replace(NO_MARKS, is_kept_apart=clip_marks.is_kept_apart, voice=clip_marks.voice)
        )
        linked_marks.append(_mark_clip(segment.text, joined_marks, matcher))
    return replace(transcript, segments=tuple(linked_segments), clip_marks=tuple(linked_marks))


def _find_rows_to_join(transcript: RushTranscript, row: int, matcher: _DialogMatcher) -> list[int]:
    """The rows of the clips from `row` that are one dialog said with pauses (only `row`: the clip alone)."""
    segments, all_marks = transcript.segments, transcript.clip_marks
    if all_marks[row].is_kind_set_by_user:
        return [row]
    voice = all_marks[row].voice
    alone_match = matcher.find_best_match(segments[row].text, voice)
    if alone_match is not None and alone_match.coverage >= 1.0 and alone_match.is_whole_take():
        return [row]  # the whole dialog already: nothing to join (and no time spent on it)
    alone_similarities = [_get_similarity(alone_match)]
    is_partial_take = not alone_match.is_whole_take() if alone_match is not None else True
    candidate_rows = [row]
    rows_to_join = [row]
    for next_row in _list_next_rows_of_voice(transcript, row, matcher.settings):
        candidate_rows.append(next_row)
        next_match = matcher.find_best_match(segments[next_row].text, voice)
        alone_similarities.append(_get_similarity(next_match))
        is_partial_take = is_partial_take and (next_match is None or not next_match.is_whole_take())
        parts = tuple(segments[candidate_row] for candidate_row in candidate_rows)
        joined_match = matcher.find_best_match(_join_segments(parts).text, voice)
        if joined_match is None or not joined_match.is_whole_take():
            continue
        if not matcher.are_parts_in_order(parts, joined_match.position):
            continue
        is_breath = candidate_rows == list(range(row, next_row + 1)) and _is_breath(segments, candidate_rows)
        if is_breath and joined_match.best_similarity > alone_similarities[0]:
            rows_to_join = list(candidate_rows)
        elif is_partial_take and joined_match.best_similarity > max(alone_similarities):
            rows_to_join = list(candidate_rows)
    return rows_to_join


def _list_next_rows_of_voice(transcript: RushTranscript, row: int, settings: MatchingSettings) -> list[int]:
    """The next clips of `row`'s voice that may be joined to it: a few, each at most the partial takes' pause after
    the previous one, up to a clip the user marked or kept apart, or a clip of another voice (the director reading the
    other lines, the other character: the parts around it are each a part of the dialog, never one clip over it)."""
    segments, all_marks = transcript.segments, transcript.clip_marks
    voice = all_marks[row].voice
    next_rows: list[int] = []
    previous_row = row
    for next_row in range(row + 1, len(segments)):
        if len(next_rows) == _get_rules().join_largest_clip_count - 1:
            break
        if all_marks[next_row].voice != voice:
            break
        if (
            _is_user_marked(all_marks[next_row])
            or all_marks[next_row].is_kept_apart
            or is_outtake(transcript, next_row)
        ):
            break
        pause_seconds = segments[next_row].start_seconds - segments[previous_row].end_seconds
        if pause_seconds > max(settings.partial_take_largest_pause_seconds, _get_rules().join_largest_pause_seconds):
            break
        next_rows.append(next_row)
        previous_row = next_row
    return next_rows


def _is_breath(segments: tuple[SubtitleSegment, ...], rows: list[int]) -> bool:
    """Every part starts at most a breath after the previous one."""
    return all(
        segments[next_row].start_seconds - segments[previous_row].end_seconds <= _get_rules().join_largest_pause_seconds
        for previous_row, next_row in itertools.pairwise(rows)
    )


def _get_similarity(clip_match: _ClipMatch | None) -> float:
    return clip_match.best_similarity if clip_match is not None else 0.0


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
    if take_kind is None and clip_match is not None and _is_known_voice_part(clip_match, clip_marks.voice, matcher):
        take_kind = TakeKind.GOOD  # "Hi": one word, but the voice's character's next words
    if take_kind is None:
        clip_link = None
        excluded_match = _find_excluded_take(clip_text, clip_marks.voice, matcher)
        if excluded_match is not None:  # kept: it says why the clip is an outtake (or the user's kind makes it a take)
            dialog_line = matcher.dialog_lines[excluded_match.position]
            kind = clip_marks.kind if clip_marks.is_kind_set_by_user else TakeKind.OUTTAKE
            return replace(clip_marks, link=ClipLink(dialog_line.line_index, dialog_line.text), kind=kind)
    else:
        dialog_line = matcher.dialog_lines[clip_match.position]
        part = clip_match.part if clip_match.is_good_part() or not clip_match.is_whole_take() else None
        clip_link = ClipLink(
            dialog_line.line_index, dialog_line.text, (part.first_word, part.last_word) if part else None
        )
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


def _is_known_voice_part(clip_match: _ClipMatch, voice: int | None, matcher: _DialogMatcher) -> bool:
    """A part too short to be sure of alone ("Hi"), all words of the dialog, at its place, of the voice's character."""
    part = clip_match.part
    is_clean = (
        part is not None
        and clip_match.is_part_on_sentences
        and part.precision >= 1.0
        and part.similarity >= _get_rules().good_take_similarity
    )
    is_known = matcher.is_voice_character(clip_match.position, voice)
    return is_clean and is_known and matcher.is_expected_place(clip_match.position)


def _get_take_kind(clip_match: _ClipMatch) -> TakeKind | None:
    """Good take (the whole dialog, or a part of it said well), bad take, or None (not a take of this dialog)."""
    if clip_match.is_whole_take() or clip_match.is_good_part():
        return TakeKind.GOOD
    is_made_of_dialog_words = clip_match.precision >= _get_rules().bad_take_precision
    if is_made_of_dialog_words and clip_match.matched_word_count >= _get_rules().bad_take_shortest_match_words:
        return TakeKind.BAD
    return None


def _get_rules() -> MatchingRules:
    return get_configuration().rushes.matching
