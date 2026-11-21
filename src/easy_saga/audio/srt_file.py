"""SubRip subtitles (.srt): timed lines of text, the format of the rushes' transcripts.

    1
    00:00:01,250 --> 00:00:03,900
    Par ici ! Vite !

Blocks are numbered from 1 and separated by a blank line; times are HH:MM:SS,mmm (a comma before the milliseconds).
"""

import re
from dataclasses import dataclass

_TIME_LINE_PATTERN = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{3})")


@dataclass(frozen=True)
class SubtitleSegment:
    """One timed line of a transcript (seconds from the start of the audio file)."""

    start_seconds: float
    end_seconds: float
    text: str


def write_srt(segments: tuple[SubtitleSegment, ...]) -> str:
    """The segments as the text of an .srt file."""
    blocks = [
        f"{block_number}\n{_format_srt_time(segment.start_seconds)} --> {_format_srt_time(segment.end_seconds)}\n"
        f"{segment.text}\n"
        for block_number, segment in enumerate(segments, start=1)
    ]
    return "\n".join(blocks)


def read_srt(srt_text: str) -> tuple[SubtitleSegment, ...]:
    """The segments of an .srt text (blocks without a valid time line are skipped)."""
    segments = []
    for block_text in re.split(r"\n\s*\n", srt_text.replace("\r\n", "\n").strip()):
        segment = _read_srt_block(block_text.splitlines())
        if segment is not None:
            segments.append(segment)
    return tuple(segments)


def _read_srt_block(block_lines: list[str]) -> SubtitleSegment | None:
    """Number line (optional), time line, then the text lines."""
    for line_index, block_line in enumerate(block_lines):
        time_match = _TIME_LINE_PATTERN.search(block_line)
        if time_match is not None:
            time_parts = [int(time_part) for time_part in time_match.groups()]
            return SubtitleSegment(
                start_seconds=_to_seconds(*time_parts[:4]),
                end_seconds=_to_seconds(*time_parts[4:]),
                text="\n".join(block_lines[line_index + 1 :]).strip(),
            )
    return None


def _to_seconds(hours: int, minutes: int, seconds: int, milliseconds: int) -> float:
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def _format_srt_time(seconds: float) -> str:
    total_milliseconds = max(0, round(seconds * 1000))
    total_seconds, milliseconds = divmod(total_milliseconds, 1000)
    total_minutes, seconds_part = divmod(total_seconds, 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d},{milliseconds:03d}"
