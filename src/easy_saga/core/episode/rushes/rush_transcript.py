"""The transcript of a rush (speech to text), and whether it still matches the audio file."""

from dataclasses import dataclass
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
