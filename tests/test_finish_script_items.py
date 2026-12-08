"""The script read as what the finished episode's subtitles can show."""

from pathlib import Path

from easy_saga.core.episode.finish.finish_script_items import (
    SubtitleKind,
    list_finish_items,
    remove_direction_brackets,
    show_in_parentheses,
)
from finish_script_fixtures import analyze_finish_script


def test_items_follow_the_script_with_their_kind_speaker_and_text(tmp_path: Path):
    items = list_finish_items(analyze_finish_script(tmp_path))

    described = [(item.kind, item.speaker, item.shown_text) for item in items]
    assert described[:4] == [
        (SubtitleKind.SOUND_DESIGN, "", "(Musique de tournoi)"),
        (SubtitleKind.DIALOG, "Annonceur", "Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !"),
        (SubtitleKind.CHARACTER_SOUND, "Ossatueur", "(Cri de victoire)"),
        (SubtitleKind.DIALOG, "Joris", "Bravo Ossatueur, on a gagné le tournoi !"),
    ]
    assert [item.order for item in items] == list(range(len(items)))


def test_an_indication_inside_a_speech_stays_in_its_text_but_not_in_its_words(tmp_path: Path):
    items = list_finish_items(analyze_finish_script(tmp_path))

    finale = next(item for item in items if "finale" in item.shown_text)
    assert finale.shown_text == "(au micro) Quelle finale, mesdames et messieurs !"
    assert finale.spoken_text == "Quelle finale, mesdames et messieurs !"


def test_sounds_carry_the_words_to_look_for(tmp_path: Path):
    items = list_finish_items(analyze_finish_script(tmp_path))

    explosion = next(item for item in items if "explosion" in item.shown_text)
    assert (explosion.kind, explosion.shown_text, explosion.sound_text) == (
        SubtitleKind.SOUND_DESIGN,
        "(explosion sourde)",
        "explosion sourde",
    )
    cry = items[2]
    assert (cry.spoken_text, cry.sound_text) == ("", "Cri de victoire")


def test_a_sound_line_after_a_speech_is_not_the_speakers(tmp_path: Path):
    text = "RÉMI\nMe voilà madame !\n(bruit de pleins de chats)\n\n"
    for speaker, dialog in [("VIEILLE DAME", "Au secours !"), ("RÉMI", "J'arrive."), ("VIEILLE DAME", "Merci.")] * 3:
        text += f"{speaker}\n{dialog}\n\n"
    items = list_finish_items(analyze_finish_script(tmp_path, text))

    assert [(item.kind, item.speaker) for item in items[:2]] == [
        (SubtitleKind.DIALOG, "RÉMI"),
        (SubtitleKind.SOUND_DESIGN, ""),
    ]


def test_direction_brackets_are_shown_as_parentheses():
    assert show_in_parentheses("<boum>") == "(boum)"
    assert show_in_parentheses("[Cri de victoire]") == "(Cri de victoire)"
    assert show_in_parentheses("Bruitage de train") == "(Bruitage de train)"
    assert remove_direction_brackets(" (au loin) ") == "au loin"
