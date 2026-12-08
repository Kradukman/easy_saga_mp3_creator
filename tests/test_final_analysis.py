"""The finished episode analysed in one call: rows from the transcript and the script, the user's work kept."""

from dataclasses import replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.finish.final_analysis import analyze_final_episode, compute_final_signature
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleStatus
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
