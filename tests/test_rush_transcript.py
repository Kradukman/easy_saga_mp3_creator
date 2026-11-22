"""A rush transcript: valid while its audio file is unchanged, and its edits (lines added, texts, kinds, links,
voices, joins and splits) as pure functions."""

import os

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    NO_MARKS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    build_rush_transcript,
    is_outtake,
    is_transcript_current,
    list_voices,
    resolve_clip_link,
    with_added_segment,
    with_clip_kind,
    with_clip_linked,
    with_clip_marks,
    with_clip_unlinked,
    with_clip_voice,
    with_clip_voices,
    with_segment_split,
    with_segment_text,
    with_segment_times,
    with_segments_joined,
    with_voice_as_outtakes,
    with_voices_merged,
    with_voices_said_different,
    without_segment,
)
from voice_merging_fixtures import C3PO, LUKE, _transcript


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


def _three_clips():
    segments = (SubtitleSegment(1, 2, "Luc !"), SubtitleSegment(3, 4, "Mike !"), SubtitleSegment(5, 6, "Luc encore."))
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, segments)


def test_the_clips_of_an_outtake_voice_are_outtakes_and_a_clip_can_change_voice():
    voiced = with_clip_voices(_three_clips(), (1, 2, 1))
    assert list_voices(voiced) == (1, 2)
    assert list_voices(_three_clips()) == ()  # not found yet

    director_apart = with_voice_as_outtakes(voiced, 2, True)
    assert [is_outtake(director_apart, row) for row in range(3)] == [False, True, False]
    moved = with_clip_voice(director_apart, 2, 2)  # grouped wrong: the director said it
    assert [is_outtake(moved, row) for row in range(3)] == [False, True, True]
    assert not is_outtake(with_voice_as_outtakes(moved, 2, False), 1)  # playing again
    assert with_clip_voices(moved, (1, 1, 2)).outtake_voices == frozenset()  # found again: decided again


def test_joined_and_split_clips_keep_their_voice():
    voiced = with_clip_voices(_three_clips(), (2, 2, 1))

    joined = with_segments_joined(voiced, 0, 1)
    assert [marks.voice for marks in joined.clip_marks] == [2, 1]
    split = with_segment_split(joined, 0, 1.5)
    assert [marks.voice for marks in split.clip_marks] == [2, 2, 1]


def test_a_clips_own_kind_sets_it_aside_or_brings_it_back_from_its_voice():
    director_apart = with_voice_as_outtakes(with_clip_voices(_three_clips(), (1, 2, 1)), 2, True)

    assert is_outtake(with_clip_kind(director_apart, 0, TakeKind.BLOOPER), 0)  # the actor laughs: a blooper
    assert is_outtake(with_clip_kind(director_apart, 0, TakeKind.OUTTAKE), 0)
    assert not is_outtake(with_clip_kind(director_apart, 1, TakeKind.GOOD), 1)  # the director really plays this one
    assert is_outtake(with_clip_kind(director_apart, 1, None), 1)  # no kind: its voice decides


def test_a_clip_kinded_outtake_by_the_linking_is_set_aside_too():
    stray = with_clip_marks(_three_clips(), 1, ClipMarks(kind=TakeKind.OUTTAKE))
    assert is_outtake(stray, 1)
    assert not is_outtake(stray, 0)


def test_a_link_by_the_user_is_kept_and_an_unlink_drops_only_the_automatic_kind():
    automatic_marks = ClipMarks(ClipLink(4, "Par ici !"), TakeKind.BAD)
    user_kind_marks = ClipMarks(ClipLink(4, "Par ici !"), TakeKind.GOOD, is_kind_set_by_user=True)
    transcript = RushTranscript(
        "/rushes/take.wav",
        "fr",
        1,
        1,
        (SubtitleSegment(0.0, 1.0, "Par ici"), SubtitleSegment(2.0, 3.0, "Par ici !")),
        (automatic_marks, user_kind_marks),
    )

    linked = with_clip_linked(transcript, 0, ClipLink(8, "Vite, par ici !"))
    unlinked = with_clip_unlinked(with_clip_unlinked(transcript, 0), 1)

    assert (linked.clip_marks[0].link, linked.clip_marks[0].is_link_set_by_user) == (
        ClipLink(8, "Vite, par ici !"),
        True,
    )
    assert linked.clip_marks[0].kind == TakeKind.BAD  # the kind stays: only the link changed
    assert [(marks.link, marks.is_link_set_by_user) for marks in unlinked.clip_marks] == [(None, True), (None, True)]
    assert [marks.kind for marks in unlinked.clip_marks] == [None, TakeKind.GOOD]  # the user's kind stays


def test_merged_voices_follow_the_kept_one():
    three_voices = with_voices_said_different(
        _transcript((1, C3PO), (2, C3PO), (3, LUKE), outtake_voices=frozenset({2, 3})), 2, 3
    )

    merged = with_voices_merged(three_voices, merged_voice=2, kept_voice=1)

    assert [clip_marks.voice for clip_marks in merged.clip_marks] == [1, 1, 3]
    assert merged.outtake_voices == frozenset({3})  # voice 2's clips follow voice 1: playing
    assert merged.different_voice_pairs == frozenset()
    assert with_voices_merged(with_voice_as_outtakes(merged, 1, True), 3, 1).outtake_voices == frozenset({1})
