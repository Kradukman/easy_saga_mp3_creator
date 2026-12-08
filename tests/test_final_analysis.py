"""The finished episode analysed in one call: rows from the transcript and the script, the user's work kept."""

from dataclasses import replace
from pathlib import Path

import numpy

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.finish.final_analysis import analyze_final_episode, compute_final_signature
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleStatus
from easy_saga.core.episode.finish.heard_voices import build_heard_voices
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from finish_script_fixtures import analyze_finish_script

_SEGMENTS = (
    SubtitleSegment(2.0, 5.0, "Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !"),
    SubtitleSegment(5.5, 6.0, "Aaaah !"),
    SubtitleSegment(7.0, 9.0, "Bravo Ossatueur, on a gagné le tournoi !"),
    SubtitleSegment(10.0, 12.0, "Quelle finale, mesdames et messieurs !"),
    SubtitleSegment(16.0, 18.0, "Qu'est-ce que c'était que ce bruit ?"),
)


def _transcript() -> RushTranscript:
    return RushTranscript("/audio/finale.mp3", "fr", 100, 200, _SEGMENTS)


def test_the_subtitles_are_the_script_heard_with_its_sounds(tmp_path: Path):
    subtitles = analyze_final_episode(_transcript(), analyze_finish_script(tmp_path), None, FinalSubtitles())

    shown = [row.build_shown_text() for row in subtitles.rows if row.status is not SubtitleStatus.REMOVED]
    assert shown[:5] == [
        "(Musique de tournoi)",
        "Annonceur: Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !",
        "Ossatueur: (Cri de victoire)",
        "Joris: Bravo Ossatueur, on a gagné le tournoi !",
        "Annonceur: (au micro) Quelle finale, mesdames et messieurs !",
    ]
    assert "(explosion sourde)" in shown
    assert subtitles.signature


def test_a_new_analysis_keeps_the_users_edit(tmp_path: Path):
    analyzed_script = analyze_finish_script(tmp_path)
    first = analyze_final_episode(_transcript(), analyzed_script, None, FinalSubtitles())
    edited_rows = [replace(row, text="Bravo !", is_edited=True) if "Bravo" in row.text else row for row in first.rows]

    again = analyze_final_episode(_transcript(), analyzed_script, None, FinalSubtitles(tuple(edited_rows)))

    assert any(row.text == "Bravo !" for row in again.rows)


def test_the_signature_changes_with_what_was_heard(tmp_path: Path):
    analyzed_script = analyze_finish_script(tmp_path)
    other_transcript = replace(_transcript(), segments=_SEGMENTS[:2])

    signature = compute_final_signature(_transcript(), analyzed_script, False)

    assert signature == compute_final_signature(_transcript(), analyzed_script, False)
    assert signature != compute_final_signature(other_transcript, analyzed_script, False)
    assert signature != compute_final_signature(_transcript(), analyzed_script, True)


_EXCHANGE_SCRIPT = """Scène 1

Joe : Hello Frank. I'm so happy to be here. Are you ready to give me one of your famous whisky?

Frank : Hi. Good to see you Joe.

Joe : Then pour me a glass, old friend.

Frank : Here you go, my dear friend.

Joe : This whisky is really excellent tonight.

Frank : I made it myself last winter.

Joe : You are a man of many talents.
"""
_JOE_VOICE, _FRANK_VOICE = [1.0, 0.0], [0.0, 1.0]
_HEARD = [
    ("Hello Frank.", _JOE_VOICE),
    ("Hi.", _FRANK_VOICE),
    ("I'm so happy to be here.", _JOE_VOICE),
    ("Good to see you Joe.", _FRANK_VOICE),
    ("Are you ready to give me one of your famous whisky?", _JOE_VOICE),
    ("Then pour me a glass, old friend.", _JOE_VOICE),
    ("Here you go, my dear friend.", _FRANK_VOICE),
    ("This whisky is really excellent tonight.", _JOE_VOICE),
    ("I made it myself last winter.", _FRANK_VOICE),
    ("You are a man of many talents.", _JOE_VOICE),
    ("Wow, that smells so good!", _FRANK_VOICE),  # not in the script
]


def _analyze_exchange(tmp_path: Path, is_voice_known: bool) -> FinalSubtitles:
    segments = tuple(
        SubtitleSegment(index * 2.5, index * 2.5 + 2.0, text) for index, (text, _voice) in enumerate(_HEARD)
    )
    transcript = RushTranscript("/audio/exchange.mp3", "en", 1, 1, segments)
    voices = build_heard_voices(numpy.array([voice for _text, voice in _HEARD]), segments, "campplus")
    return analyze_final_episode(
        transcript,
        analyze_finish_script(tmp_path, _EXCHANGE_SCRIPT),
        None,
        FinalSubtitles(),
        heard_voices=voices if is_voice_known else None,
    )


def _row_of(subtitles: FinalSubtitles, heard_text: str):
    return next(row for row in subtitles.rows if row.heard_text == heard_text)


def test_with_the_voices_a_short_part_and_a_line_not_in_the_script_get_their_character(tmp_path: Path):
    with_voices = _analyze_exchange(tmp_path, is_voice_known=True)

    hi = _row_of(with_voices, "Hi.")
    assert (hi.status, hi.build_shown_text()) == (SubtitleStatus.MATCHED, "Frank: Hi.")
    assert _row_of(with_voices, "Wow, that smells so good!").speaker == "Frank"
    assert _row_of(with_voices, "I'm so happy to be here.").build_shown_text() == "Joe: I'm so happy to be here."


def test_without_the_voices_a_short_part_stays_a_line_of_no_one(tmp_path: Path):
    without_voices = _analyze_exchange(tmp_path, is_voice_known=False)

    hi = _row_of(without_voices, "Hi.")
    assert (hi.status, hi.speaker) == (SubtitleStatus.ADDED, "")
    assert _row_of(without_voices, "Wow, that smells so good!").speaker == ""
