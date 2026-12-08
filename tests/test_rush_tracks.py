"""A track per rush: each character's clips of a rush at their rush times, of every kind the user selected."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.montage.montage_model import MontageColors, MontageNames, MontageOptions
from easy_saga.core.episode.montage.rush_tracks import build_clip_name, build_rush_tracks, cut_rush_clip
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

JOE_LINE = DialogLine(2, "JOE", "SCENE 1", "Where were you?")
ANN_LINE = DialogLine(4, "ANN", "SCENE 1", "Here.")
DIALOGS = (JOE_LINE, ANN_LINE)
EVERY_KIND = MontageOptions(is_not_a_take_included=True, is_outtake_included=True, is_blooper_included=True)


def _linked(start_seconds, end_seconds, dialog, kind=None, voice=None):
    return SubtitleSegment(start_seconds, end_seconds, dialog.text), ClipMarks(
        ClipLink(dialog.line_index, dialog.text), kind, voice=voice
    )


def _unlinked(start_seconds, end_seconds, text, kind=None, voice=None):
    return SubtitleSegment(start_seconds, end_seconds, text), ClipMarks(None, kind, voice=voice)


def _transcript(rush_path, *clips, outtake_voices=()):
    segments = tuple(segment for segment, _marks in clips)
    marks = tuple(clip_marks for _segment, clip_marks in clips)
    return RushTranscript(rush_path, "en", 1, 1, segments, marks, outtake_voices=tuple(outtake_voices))


def _clip_names(tracks):
    return {track.name: [clip.name for clip in track.clips] for track in tracks}


def test_a_rush_with_two_characters_gives_a_track_in_each_folder_with_the_clips_at_their_rush_times():
    rush = _transcript("/rushes/Joe_Ann_01.wav", _linked(10, 12, JOE_LINE), _linked(20, 21, ANN_LINE))

    tracks_by_speaker = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), MontageOptions(clip_margin_seconds=1))

    assert [track.name for track in tracks_by_speaker["JOE"]] == ["JOE – Joe_Ann_01"]
    assert [track.name for track in tracks_by_speaker["ANN"]] == ["ANN – Joe_Ann_01"]
    joe_clip = tracks_by_speaker["JOE"][0].clips[0]
    assert (joe_clip.rush_start_seconds, joe_clip.position_seconds, joe_clip.length_seconds) == (9, 9, 4)
    assert not tracks_by_speaker["JOE"][0].is_muted


def test_each_rush_a_character_speaks_in_gives_its_own_track_named_after_the_character():
    first = _transcript("/rushes/day1.wav", _linked(0, 1, JOE_LINE))
    second = _transcript("/rushes/day2.wav", _linked(0, 1, JOE_LINE, TakeKind.BAD))

    tracks_by_speaker = build_rush_tracks(
        (first, second), DIALOGS, {}, MontageNames(), MontageOptions(), character_names={"JOE": "Joe"}
    )

    assert _clip_names(tracks_by_speaker["JOE"]) == {
        "Joe – day1": ["Good: Where were you?"],
        "Joe – day2": ["Bad: Where were you?"],
    }


def test_an_unlinked_clip_goes_to_the_nearest_take_before_it_of_the_same_voice():
    rush = _transcript(
        "/rushes/day1.wav",
        _linked(0, 1, JOE_LINE, voice=1),
        _linked(2, 3, ANN_LINE, voice=2),
        _unlinked(4, 5, "Once more", TakeKind.NOT_A_TAKE, voice=1),
    )

    tracks_by_speaker = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), EVERY_KIND)

    assert _clip_names(tracks_by_speaker["JOE"]) == {"JOE – day1": ["Good: Where were you?", "Not a take: Once more"]}


def test_a_clip_before_any_take_goes_to_the_next_take_and_a_rush_without_takes_gives_no_track():
    rush = _transcript("/rushes/day1.wav", _unlinked(0, 1, "Ready?"), _linked(2, 3, ANN_LINE))
    lonely_rush = _transcript("/rushes/day2.wav", _unlinked(0, 1, "Testing"))

    tracks_by_speaker = build_rush_tracks((rush, lonely_rush), DIALOGS, {}, MontageNames(), EVERY_KIND)

    assert _clip_names(tracks_by_speaker["ANN"]) == {"ANN – day1": ["Not a take: Ready?", "Good: Here."]}
    assert "JOE" not in tracks_by_speaker


def test_the_kinds_not_selected_are_left_out_and_a_voice_set_aside_counts_as_outtakes():
    rush = _transcript(
        "/rushes/day1.wav",
        _linked(0, 1, JOE_LINE, voice=1),
        _unlinked(2, 3, "Action!", voice=2),  # the director's voice, set aside
        _unlinked(4, 5, "Oops", TakeKind.BLOOPER, voice=1),
        outtake_voices=(2,),
    )

    only_takes = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), MontageOptions())
    with_outtakes = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), MontageOptions(is_outtake_included=True))

    assert _clip_names(only_takes["JOE"]) == {"JOE – day1": ["Good: Where were you?"]}
    assert _clip_names(with_outtakes["JOE"]) == {"JOE – day1": ["Good: Where were you?", "Outtake: Action!"]}


def test_each_clip_has_its_kinds_color():
    rush = _transcript(
        "/rushes/day1.wav",
        _linked(0, 1, JOE_LINE),
        _linked(2, 3, JOE_LINE, TakeKind.IMPROVISATION),
        _unlinked(4, 5, "Oops", TakeKind.BLOOPER),
    )
    colors = MontageColors(good_track="#111111", improvisation_track="#333333", blooper_clip="#999999")

    options = MontageOptions(is_blooper_included=True, colors=colors)

    tracks_by_speaker = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), options)

    assert [clip.color for clip in tracks_by_speaker["JOE"][0].clips] == ["#111111", "#333333", "#999999"]
    assert tracks_by_speaker["JOE"][0].color == ""  # the clips carry the colors


def test_a_cut_clip_keeps_its_speech_at_the_given_place_even_when_the_rush_starts_too_early():
    clip = cut_rush_clip("/r.wav", SubtitleSegment(0.5, 2, "Hi"), RushGain(), 1.0, 10.0, "Hi")

    assert (clip.rush_start_seconds, clip.length_seconds, clip.position_seconds) == (0.0, 3.0, 9.5)


def test_a_long_text_is_cut_in_the_clips_name():
    assert build_clip_name("Short") == "Short"
    assert build_clip_name("x" * 50) == "x" * 40 + "…"


def test_an_improvisation_of_a_voice_playing_one_character_is_that_characters_even_after_the_others_take():
    rush = _transcript(
        "/rushes/day1.wav",
        _linked(0, 1, JOE_LINE, voice=1),
        _linked(2, 3, ANN_LINE, voice=2),
        _unlinked(4, 5, "Ha, you wish!", TakeKind.IMPROVISATION, voice=2),
    )

    tracks_by_speaker = build_rush_tracks((rush,), DIALOGS, {}, MontageNames(), EVERY_KIND)

    assert _clip_names(tracks_by_speaker["ANN"]) == {"ANN – day1": ["Good: Here.", "Improvisation: Ha, you wish!"]}
