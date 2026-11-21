"""SubRip (.srt) text: written and read back with the same times and lines."""

import pytest

from easy_saga.audio.srt_file import SubtitleSegment, read_srt, write_srt

SEGMENTS = (
    SubtitleSegment(1.25, 3.9, "Par ici ! Vite !"),
    SubtitleSegment(3725.004, 3727.5, "Oh non."),
)


def test_written_srt_has_numbered_blocks_and_comma_milliseconds():
    assert write_srt(SEGMENTS) == (
        "1\n00:00:01,250 --> 00:00:03,900\nPar ici ! Vite !\n\n2\n01:02:05,004 --> 01:02:07,500\nOh non.\n"
    )


def test_srt_reads_back_to_the_same_segments():
    read_segments = read_srt(write_srt(SEGMENTS))
    assert [segment.text for segment in read_segments] == ["Par ici ! Vite !", "Oh non."]
    assert read_segments[1].start_seconds == pytest.approx(3725.004)
    assert read_segments[1].end_seconds == pytest.approx(3727.5)


def test_reads_windows_line_ends_trailing_blank_lines_and_multi_line_text():
    srt_text = "1\r\n00:00:00,000 --> 00:00:02,000\r\nLine one\r\nLine two\r\n\r\n\r\n"
    assert read_srt(srt_text) == (SubtitleSegment(0.0, 2.0, "Line one\nLine two"),)


def test_blocks_without_a_time_line_are_skipped_and_empty_text_is_kept():
    srt_text = "garbage\n\n2\n00:00:05,000 --> 00:00:06,000\n\n"
    assert read_srt(srt_text) == (SubtitleSegment(5.0, 6.0, ""),)
    assert read_srt("") == ()
