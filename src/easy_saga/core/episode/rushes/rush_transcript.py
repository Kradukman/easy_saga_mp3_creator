"""The transcript of a rush (speech to text): whether it still matches the audio file, and the user's edits."""

import bisect
from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment


@dataclass(frozen=True)
class RushTranscript:
    """Everything said in a rush, with time codes.

    Attributes:
        rush_path: The audio file it was made from.
        language: Language detected in the rush ("fr", "en"…).
        file_size, file_modified_ns: The audio file when it was transcribed: another value means it changed.
        segments: The timed lines, in order.
    """

    rush_path: str
    language: str
    file_size: int
    file_modified_ns: int
    segments: tuple[SubtitleSegment, ...]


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
    segments = transcript.segments[:row] + (segment,) + transcript.segments[row:]
    return replace(transcript, segments=segments), row


def with_segment_text(transcript: RushTranscript, row: int, text: str) -> RushTranscript:
    """The transcript with the text of line `row` corrected (its times unchanged)."""
    corrected_segment = replace(transcript.segments[row], text=text)
    return replace(
        transcript, segments=transcript.segments[:row] + (corrected_segment,) + transcript.segments[row + 1 :]
    )


def without_segment(transcript: RushTranscript, row: int) -> RushTranscript:
    """The transcript without line `row`."""
    return replace(transcript, segments=transcript.segments[:row] + transcript.segments[row + 1 :])
