"""The transcript of a rush (speech to text): whether it still matches the audio file, the user's edits, and what
each clip (timed line) is: the script dialog it is a take of, and the kind of take.
"""

import bisect
import enum
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment


class TakeKind(enum.Enum):
    """What a clip of a rush is, for the montage."""

    GOOD = "good"  # the line as written, or almost
    BAD = "bad"  # stopped in the middle, incomplete
    NOT_A_TAKE = "not_a_take"  # talk with the director, a sentence to find the voice back
    IMPROVISATION = "improvisation"  # said, but not in the script


@dataclass(frozen=True)
class ClipLink:
    """The script dialog line a clip is a take of: its index and its text, so the link follows script edits."""

    line_index: int
    line_text: str


@dataclass(frozen=True)
class ClipMarks:
    """What is known about one clip; the user's choices are never replaced by the automatic linking.

    Attributes:
        link: The dialog line it is a take of, or None.
        kind: The kind of take, or None (not decided).
        is_link_set_by_user, is_kind_set_by_user: The user chose them.
        is_kept_apart: The user split it from the clip before: the linking never joins them again.
    """

    link: ClipLink | None = None
    kind: TakeKind | None = None
    is_link_set_by_user: bool = False
    is_kind_set_by_user: bool = False
    is_kept_apart: bool = False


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
    """

    rush_path: str
    language: str
    file_size: int
    file_modified_ns: int
    segments: tuple[SubtitleSegment, ...]
    clip_marks: tuple[ClipMarks, ...] = field(default=())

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
    their texts joined. The joined clip has no marks yet (the linking gives it its own)."""
    joined_segments = transcript.segments[first_row : last_row + 1]
    joined_segment = SubtitleSegment(
        joined_segments[0].start_seconds,
        joined_segments[-1].end_seconds,
        " ".join(segment.text.strip() for segment in joined_segments if segment.text.strip()),
    )
    return replace(
        transcript,
        segments=transcript.segments[:first_row] + (joined_segment,) + transcript.segments[last_row + 1 :],
        clip_marks=transcript.clip_marks[:first_row] + (NO_MARKS,) + transcript.clip_marks[last_row + 1 :],
    )


def with_segment_split(transcript: RushTranscript, row: int, at_seconds: float) -> RushTranscript:
    """Clip `row` cut in two at `at_seconds` (inside it). Its text is cut at the word in the same proportion of the
    clip (to correct by hand if needed); both parts have no marks yet, and the second is kept apart from the first
    (the linking does not join them again). Unchanged if `at_seconds` is not inside."""
    segment = transcript.segments[row]
    if not segment.start_seconds < at_seconds < segment.end_seconds:
        return transcript
    words = segment.text.split()
    clip_part = (at_seconds - segment.start_seconds) / (segment.end_seconds - segment.start_seconds)
    cut_word = min(max(round(len(words) * clip_part), 1), len(words) - 1) if len(words) > 1 else len(words)
    first_part = SubtitleSegment(segment.start_seconds, at_seconds, " ".join(words[:cut_word]))
    second_part = SubtitleSegment(at_seconds, segment.end_seconds, " ".join(words[cut_word:]))
    return replace(
        transcript,
        segments=transcript.segments[:row] + (first_part, second_part) + transcript.segments[row + 1 :],
        clip_marks=transcript.clip_marks[:row]
        + (NO_MARKS, ClipMarks(is_kept_apart=True))
        + transcript.clip_marks[row + 1 :],
    )


def with_clip_marks(transcript: RushTranscript, row: int, clip_marks: ClipMarks) -> RushTranscript:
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
    if dialog_texts.get(clip_link.line_index) == clip_link.line_text:
        return clip_link.line_index
    same_text_indexes = [line_index for line_index, text in dialog_texts.items() if text == clip_link.line_text]
    if not same_text_indexes:
        return None
    return min(same_text_indexes, key=lambda line_index: abs(line_index - clip_link.line_index))


def _inserted(items: tuple, row: int, item: object) -> tuple:
    return items[:row] + (item,) + items[row:]


def _replaced(items: tuple, row: int, item: object) -> tuple:
    return items[:row] + (item,) + items[row + 1 :]
