"""The transcript of a rush (speech to text): whether it still matches the audio file, the user's edits, and what
each clip (timed line) is: the script dialog it is a take of, the kind of take, and whose voice says it.

The voices of a rush are numbered from 1 (the voice with the most clips). The user decides, per rush, which voices
are outtakes (e.g. the director giving the cues): their clips are kept but are never takes (never linked or
counted). One clip can also be set aside by its kind (Outtake, Blooper: kept for a future bloopers reel), or brought
back from a voice set aside by a kind of take.
"""

import bisect
import enum
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.script.line_anchor import find_anchored_index


class TakeKind(enum.Enum):
    """What a clip of a rush is, for the montage."""

    GOOD = "good"  # the line as written, or almost
    BAD = "bad"  # stopped in the middle, incomplete
    NOT_A_TAKE = "not_a_take"  # talk with the director, a sentence to find the voice back
    IMPROVISATION = "improvisation"  # said, but not in the script
    OUTTAKE = "outtake"  # set aside: never a take (e.g. the director giving a cue)
    BLOOPER = "blooper"  # set aside like an outtake, kept for the bloopers


SET_ASIDE_KINDS = frozenset({TakeKind.OUTTAKE, TakeKind.BLOOPER})  # never takes: not linked, not counted
# Linked to a dialog, maybe (an improvisation follows its dialog), but never a take of it: not counted.
NOT_TAKE_KINDS = frozenset({TakeKind.IMPROVISATION, TakeKind.NOT_A_TAKE})


@dataclass(frozen=True)
class ClipLink:
    """The script dialog line a clip is a take of: its index and its text, so the link follows script edits; `part`:
    the span of the dialog's words the clip says (first, last; `dialog_parts.py`) when it says only a part of it."""

    line_index: int
    line_text: str
    part: tuple[int, int] | None = None


@dataclass(frozen=True)
class ClipMarks:
    """What is known about one clip; the user's choices are never replaced by the automatic linking.

    Attributes:
        link: The dialog line it is a take of, or None.
        kind: The kind of take, or None (not decided).
        is_link_set_by_user, is_kind_set_by_user: The user chose them.
        is_kept_apart: The user split it from the clip before: the linking never joins them again.
        voice: The voice that says it (1, 2…), or None (the voices were not found yet).
    """

    link: ClipLink | None = None
    kind: TakeKind | None = None
    is_link_set_by_user: bool = False
    is_kind_set_by_user: bool = False
    is_kept_apart: bool = False
    voice: int | None = None


NO_MARKS = ClipMarks()


@dataclass(frozen=True)
class RushTranscript:
    """Everything said in a rush, with time codes.

    Attributes:
        rush_path: The audio file it was made from.
        language: Language detected in the rush ("fr", "en"…).
        file_size, file_modified_ns: The audio file when it was transcribed: another value means it changed.
        segments: The timed lines (clips), in order.
        clip_marks: One per segment (missing ones are filled with NO_MARKS).
        outtake_voices: The voices whose clips are outtakes (the user's choice, for this rush only).
        different_voice_pairs: Pairs of voices the user said are two people (not proposed for a merge again),
            each (smaller number, larger number).
    """

    rush_path: str
    language: str
    file_size: int
    file_modified_ns: int
    segments: tuple[SubtitleSegment, ...]
    clip_marks: tuple[ClipMarks, ...] = field(default=())
    outtake_voices: frozenset[int] = frozenset()
    different_voice_pairs: frozenset[tuple[int, int]] = frozenset()

    def __post_init__(self) -> None:
        if len(self.clip_marks) != len(self.segments):  # always one per segment, whoever built it
            padded_marks = (self.clip_marks + (NO_MARKS,) * len(self.segments))[: len(self.segments)]
            object.__setattr__(self, "clip_marks", padded_marks)


def build_rush_transcript(rush_path: Path, language: str, segments: tuple[SubtitleSegment, ...]) -> RushTranscript:
    """A transcript of `rush_path` as the file is now (its size and modification time are kept)."""
    file_status = rush_path.stat()
    return RushTranscript(str(rush_path), language, file_status.st_size, file_status.st_mtime_ns, segments)


def is_transcript_current(transcript: RushTranscript) -> bool:
    """True when the audio file is still there, unchanged since it was transcribed."""
    rush_path = Path(transcript.rush_path)
    if not rush_path.is_file():
        return False
    file_status = rush_path.stat()
    return file_status.st_size == transcript.file_size and file_status.st_mtime_ns == transcript.file_modified_ns


def is_outtake(transcript: RushTranscript, row: int) -> bool:
    """True when clip `row` is set aside (never a take). Its kind decides first: Outtake or Blooper (the user's, or
    found by the linking: a character the clip's voice cannot be playing) set it aside, a kind of take the user
    chose makes it a take, even in a voice set aside; without one, its voice decides."""
    clip_marks = transcript.clip_marks[row]
    if clip_marks.kind in SET_ASIDE_KINDS:
        return True
    if clip_marks.is_kind_set_by_user and clip_marks.kind is not None:
        return False
    return clip_marks.voice in transcript.outtake_voices


def list_voices(transcript: RushTranscript) -> tuple[int, ...]:
    """The voices found in the rush, in order (none before they are found)."""
    return tuple(sorted({clip_marks.voice for clip_marks in transcript.clip_marks if clip_marks.voice is not None}))


def with_clip_voices(transcript: RushTranscript, voices: tuple[int, ...]) -> RushTranscript:
    """The voices just found, one per clip: a new grouping, so no voice is an outtake yet, no pair decided."""
    voiced_marks = tuple(
        replace(clip_marks, voice=voice) for clip_marks, voice in zip(transcript.clip_marks, voices, strict=True)
    )
    return replace(transcript, clip_marks=voiced_marks, outtake_voices=frozenset(), different_voice_pairs=frozenset())


def with_voices_merged(transcript: RushTranscript, merged_voice: int, kept_voice: int) -> RushTranscript:
    """The two voices are one person: the merged voice's clips take the kept voice (its number, and its Plays /
    Outtakes choice); the clips' own kinds are kept. No voice is renumbered."""
    merged_marks = tuple(
        replace(clip_marks, voice=kept_voice) if clip_marks.voice == merged_voice else clip_marks
        for clip_marks in transcript.clip_marks
    )
    return replace(
        transcript,
        clip_marks=merged_marks,
        outtake_voices=transcript.outtake_voices - {merged_voice},
        different_voice_pairs=frozenset(pair for pair in transcript.different_voice_pairs if merged_voice not in pair),
    )


def with_voices_said_different(transcript: RushTranscript, first_voice: int, second_voice: int) -> RushTranscript:
    """The user says the two voices are two people: the pair is not proposed for a merge again."""
    voice_pair = (min(first_voice, second_voice), max(first_voice, second_voice))
    return replace(transcript, different_voice_pairs=transcript.different_voice_pairs | {voice_pair})


def with_voice_as_outtakes(transcript: RushTranscript, voice: int, is_outtake_voice: bool) -> RushTranscript:
    """The user says `voice` is not playing (its clips become outtakes), or is playing again."""
    if is_outtake_voice:
        return replace(transcript, outtake_voices=transcript.outtake_voices | {voice})
    return replace(transcript, outtake_voices=transcript.outtake_voices - {voice})


def with_clip_voice(transcript: RushTranscript, row: int, voice: int) -> RushTranscript:
    """The user puts clip `row` in another voice (it was grouped wrong): it follows that voice, outtake or not."""
    return with_clip_marks(transcript, row, replace(transcript.clip_marks[row], voice=voice))


def with_added_segment(transcript: RushTranscript, segment: SubtitleSegment) -> tuple[RushTranscript, int]:
    """The transcript with `segment` inserted in time order (after the lines starting at the same time), and its row."""
    segment_starts = [existing_segment.start_seconds for existing_segment in transcript.segments]
    row = bisect.bisect_right(segment_starts, segment.start_seconds)
    edited_transcript = replace(
        transcript,
        segments=_inserted(transcript.segments, row, segment),
        clip_marks=_inserted(transcript.clip_marks, row, NO_MARKS),
    )
    return edited_transcript, row


def with_segment_text(transcript: RushTranscript, row: int, text: str) -> RushTranscript:
    """The transcript with the text of line `row` corrected (its times unchanged)."""
    return replace(
        transcript, segments=_replaced(transcript.segments, row, replace(transcript.segments[row], text=text))
    )


def with_segment_times(
    transcript: RushTranscript, row: int, start_seconds: float, end_seconds: float
) -> RushTranscript:
    """The transcript with clip `row` trimmed or extended (its row stays the same)."""
    moved_segment = replace(transcript.segments[row], start_seconds=start_seconds, end_seconds=end_seconds)
    return replace(transcript, segments=_replaced(transcript.segments, row, moved_segment))


def with_segments_joined(transcript: RushTranscript, first_row: int, last_row: int) -> RushTranscript:
    """Clips `first_row` to `last_row` made one (a dialog said with pauses): from the first start to the last end,
    their texts joined. The joined clip has no marks yet (the linking gives it its own), but the first clip's voice."""
    joined_segments = transcript.segments[first_row : last_row + 1]
    joined_segment = SubtitleSegment(
        joined_segments[0].start_seconds,
        joined_segments[-1].end_seconds,
        " ".join(segment.text.strip() for segment in joined_segments if segment.text.strip()),
    )
    return replace(
        transcript,
        segments=transcript.segments[:first_row] + (joined_segment,) + transcript.segments[last_row + 1 :],
        clip_marks=transcript.clip_marks[:first_row]
        + (ClipMarks(voice=transcript.clip_marks[first_row].voice),)
        + transcript.clip_marks[last_row + 1 :],
    )


def with_segment_split(transcript: RushTranscript, row: int, at_seconds: float) -> RushTranscript:
    """Clip `row` cut in two at `at_seconds` (inside it). Its text is cut at the word in the same proportion of the
    clip (to correct by hand if needed); both parts have no marks yet but the clip's voice (each part's voice can be
    fixed then), and the second is kept apart from the first (the linking does not join them again). Unchanged if
    `at_seconds` is not inside."""
    segment = transcript.segments[row]
    if not segment.start_seconds < at_seconds < segment.end_seconds:
        return transcript
    words = segment.text.split()
    clip_part = (at_seconds - segment.start_seconds) / (segment.end_seconds - segment.start_seconds)
    cut_word = min(max(round(len(words) * clip_part), 1), len(words) - 1) if len(words) > 1 else len(words)
    voice = transcript.clip_marks[row].voice
    first_part = SubtitleSegment(segment.start_seconds, at_seconds, " ".join(words[:cut_word]))
    second_part = SubtitleSegment(at_seconds, segment.end_seconds, " ".join(words[cut_word:]))
    return replace(
        transcript,
        segments=transcript.segments[:row] + (first_part, second_part) + transcript.segments[row + 1 :],
        clip_marks=transcript.clip_marks[:row]
        + (ClipMarks(voice=voice), ClipMarks(is_kept_apart=True, voice=voice))
        + transcript.clip_marks[row + 1 :],
    )


def with_clip_marks(transcript: RushTranscript, row: int, clip_marks: ClipMarks) -> RushTranscript:
    """The transcript with the marks of one clip replaced."""
    return replace(transcript, clip_marks=_replaced(transcript.clip_marks, row, clip_marks))


def with_clip_kind(transcript: RushTranscript, row: int, take_kind: TakeKind | None) -> RushTranscript:
    """The user chose the kind of take of clip `row` (None: no kind); the automatic linking keeps it."""
    chosen_marks = replace(transcript.clip_marks[row], kind=take_kind, is_kind_set_by_user=True)
    return with_clip_marks(transcript, row, chosen_marks)


def with_clip_linked(transcript: RushTranscript, row: int, clip_link: ClipLink) -> RushTranscript:
    """The user linked clip `row` to this dialog; the automatic linking keeps it."""
    linked_marks = replace(transcript.clip_marks[row], link=clip_link, is_link_set_by_user=True)
    return with_clip_marks(transcript, row, linked_marks)


def with_clip_unlinked(transcript: RushTranscript, row: int) -> RushTranscript:
    """The user says clip `row` is a take of no dialog; it stays so. Its automatic kind goes with the link,
    a kind the user chose stays."""
    clip_marks = transcript.clip_marks[row]
    unlinked_marks = replace(
        clip_marks,
        link=None,
        is_link_set_by_user=True,
        kind=clip_marks.kind if clip_marks.is_kind_set_by_user else None,
    )
    return with_clip_marks(transcript, row, unlinked_marks)


def without_segment(transcript: RushTranscript, row: int) -> RushTranscript:
    """The transcript without line `row` (and its marks)."""
    return replace(
        transcript,
        segments=transcript.segments[:row] + transcript.segments[row + 1 :],
        clip_marks=transcript.clip_marks[:row] + transcript.clip_marks[row + 1 :],
    )


def resolve_clip_link(clip_link: ClipLink, dialog_texts: Mapping[int, str]) -> int | None:
    """Where the linked dialog is in the script now (`dialog_texts`: each dialog's text by its first line index):
    its index if its text is still there, else the nearest dialog with the same text (the script was edited),
    else None (the dialog is gone)."""
    return find_anchored_index(clip_link.line_index, clip_link.line_text, dialog_texts)


def _inserted(items: tuple, row: int, item: object) -> tuple:
    return items[:row] + (item,) + items[row:]


def _replaced(items: tuple, row: int, item: object) -> tuple:
    return items[:row] + (item,) + items[row + 1 :]
