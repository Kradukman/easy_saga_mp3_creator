"""A transcript stays valid while its audio file is unchanged."""

import os

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    NO_MARKS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    build_rush_transcript,
    is_transcript_current,
    resolve_clip_link,
    with_added_segment,
    with_clip_marks,
    with_segment_text,
    with_segment_split,
    with_segment_times,
    with_segments_joined,
    without_segment,
)


def test_a_transcript_is_current_until_its_file_changes_or_goes_away(tmp_path):
    rush_path = tmp_path / "take.wav"
    rush_path.write_bytes(b"audio")
    transcript = build_rush_transcript(rush_path, "fr", (SubtitleSegment(0.0, 1.0, "Bonjour."),))
    assert transcript.rush_path == str(rush_path)
    assert is_transcript_current(transcript)

    rush_path.write_bytes(b"other audio")
    assert not is_transcript_current(transcript)

    rush_path.write_bytes(b"audio")
    os.utime(rush_path, ns=(1, 1))
    assert not is_transcript_current(transcript)  # same size, other modification time

    rush_path.unlink()
    assert not is_transcript_current(transcript)


TRANSCRIPT = RushTranscript(
    "/rushes/take.wav", "fr", 10, 20, (SubtitleSegment(1.0, 2.0, "Un."), SubtitleSegment(5.0, 6.0, "Trois."))
)


def test_an_added_line_goes_in_time_order():
    shout = SubtitleSegment(3.0, 3.5, "Aaargh !")
    edited_transcript, row = with_added_segment(TRANSCRIPT, shout)
    assert row == 1
    assert [segment.text for segment in edited_transcript.segments] == ["Un.", "Aaargh !", "Trois."]
    assert len(TRANSCRIPT.segments) == 2  # the original is unchanged
    _, first_row = with_added_segment(TRANSCRIPT, SubtitleSegment(0.0, 0.5, ""))
    assert first_row == 0


def test_a_line_text_is_corrected_and_a_line_deleted():
    corrected_transcript = with_segment_text(TRANSCRIPT, 1, "Deux.")
    assert corrected_transcript.segments[1] == SubtitleSegment(5.0, 6.0, "Deux.")
    assert without_segment(TRANSCRIPT, 0).segments == (SubtitleSegment(5.0, 6.0, "Trois."),)
    assert TRANSCRIPT.segments[1].text == "Trois."


GOOD_TAKE_OF_LINE_4 = ClipMarks(ClipLink(4, "Un."), TakeKind.GOOD)


def test_every_segment_has_marks_and_they_follow_the_edits():
    assert TRANSCRIPT.clip_marks == (NO_MARKS, NO_MARKS)
    marked_transcript = with_clip_marks(TRANSCRIPT, 0, GOOD_TAKE_OF_LINE_4)

    with_shout, _row = with_added_segment(marked_transcript, SubtitleSegment(0.2, 0.5, "Ah !"))
    assert with_shout.clip_marks == (NO_MARKS, GOOD_TAKE_OF_LINE_4, NO_MARKS)
    assert without_segment(with_shout, 0).clip_marks == (GOOD_TAKE_OF_LINE_4, NO_MARKS)


def test_a_clip_is_trimmed_in_place():
    trimmed_transcript = with_segment_times(TRANSCRIPT, 0, 1.25, 1.75)
    assert trimmed_transcript.segments[0] == SubtitleSegment(1.25, 1.75, "Un.")
    assert trimmed_transcript.segments[1] == TRANSCRIPT.segments[1]


def test_a_link_follows_its_line_when_the_script_is_edited():
    clip_link = ClipLink(2, "Hello all")
    assert resolve_clip_link(clip_link, dict(enumerate(("A", "B", "Hello all", "C")))) == 2
    moved_up = dict(enumerate(("A", "Hello all", "B", "C", "Hello all")))
    assert resolve_clip_link(clip_link, moved_up) == 1  # the nearest of the same text
    assert resolve_clip_link(clip_link, dict(enumerate(("A", "B", "Hello everyone")))) is None


def test_clips_are_joined_and_split_with_their_marks_in_step():
    three_clips = RushTranscript(
        "/rushes/take.wav",
        "fr",
        1,
        1,
        (
            SubtitleSegment(1.0, 2.0, "Non R2,"),
            SubtitleSegment(2.1, 3.0, "pas de télé."),
            SubtitleSegment(5, 6, "Bip."),
        ),
        (GOOD_TAKE_OF_LINE_4,),
    )

    joined = with_segments_joined(three_clips, 0, 1)

    assert joined.segments[0] == SubtitleSegment(1.0, 3.0, "Non R2, pas de télé.")
    assert joined.clip_marks == (NO_MARKS, NO_MARKS)
    split = with_segment_split(joined, 0, 1.5)  # a quarter of the clip: the first of four words
    assert split.segments[:2] == (SubtitleSegment(1.0, 1.5, "Non"), SubtitleSegment(1.5, 3.0, "R2, pas de télé."))
    assert len(split.clip_marks) == 3
    assert with_segment_split(joined, 0, 4.0) == joined  # not inside the clip: unchanged
