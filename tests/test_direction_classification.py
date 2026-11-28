"""Tests for sound design / music / indication classification of directions."""

import pytest

from easy_saga.core.episode.script.analysis.direction_classification import classify_direction_text
from easy_saga.core.episode.script.script_element_type import ScriptElementType


@pytest.mark.parametrize(
    ("direction_text", "expected_type"),
    [
        ("Bruitage de fin de mission.", ScriptElementType.SOUND_DESIGN),
        ("[Bruitage apparition]", ScriptElementType.SOUND_DESIGN),
        ("(Bruit de pont qui s'abaisse)", ScriptElementType.SOUND_DESIGN),
        ("Ambiance boite.", ScriptElementType.SOUND_DESIGN),
        ("Son de cloche au loin", ScriptElementType.SOUND_DESIGN),
        ("[Générique]", ScriptElementType.MUSIC),
        ("Musique Xananas", ScriptElementType.MUSIC),
        ("(Frifritte annihile le Choco-grailleur > musique de win)", ScriptElementType.MUSIC),
        ("[plan noir de la cave. Il met son casque et allume l'ordi]", ScriptElementType.INDICATION),
        ("(entre en trombe)", ScriptElementType.INDICATION),
    ],
)
def test_direction_type_from_keywords(direction_text, expected_type):
    direction_type, _is_doubtful = classify_direction_text(direction_text)
    assert direction_type == expected_type


def test_sound_and_music_together_is_doubtful():
    direction_type, is_doubtful = classify_direction_text("(On entend des pods qui tombent, musique Helldivers)")
    assert direction_type == ScriptElementType.SOUND_DESIGN and is_doubtful


def test_short_standalone_direction_without_keyword_is_doubtful():
    assert classify_direction_text("[Un temps]") == (ScriptElementType.INDICATION, True)
    assert classify_direction_text("(hurlant)", is_standalone=False) == (ScriptElementType.INDICATION, False)


@pytest.mark.parametrize(
    "direction",
    [  # real lines of the example scripts, without a sound keyword
        "(Frifritte tire)",
        "(la foule applaudit)",
        "Synergisation. Silence. La porte s’ouvre.",
        "(coup de marteau)",
        "[porte]",
        "[Crash métal]",
        "(Explosions)",
        "[Téléphone qui sonne]",
        "Raccroche.",
    ],
)
def test_a_sound_found_by_the_glossary_is_sound_design_to_check(direction):
    assert classify_direction_text(direction) == (ScriptElementType.SOUND_DESIGN, True)


@pytest.mark.parametrize(
    "direction",
    [
        "(baille)",  # what an actor does with the voice
        "(grogne)",
        "(hurlant)",
        "(court)",
        "(au loin au téléphone)",  # speaking on the phone
        "(Thuna lui attrape le poignet et commence à le tordre)",  # long: a description, not read by the glossary
        "(se retourne vers Thuna)",
        "(S’asseyent dans le canapé)",  # an act, no sound by itself
    ],
)
def test_acting_directions_stay_indications(direction):
    assert classify_direction_text(direction, is_standalone=False)[0] == ScriptElementType.INDICATION


def test_keywords_stay_sure():
    assert classify_direction_text("(bruitage de porte)") == (ScriptElementType.SOUND_DESIGN, False)


@pytest.mark.parametrize(
    ("direction", "expected"),
    [
        ("Ambiance taverne", (ScriptElementType.PLACE, False)),  # a keyword and a place: sure
        ("Bruitage de bar", (ScriptElementType.PLACE, False)),
        ("Ambiance gare, train qui arrive", (ScriptElementType.PLACE, False)),
        ("Bruitage de chambre d'hôpital", (ScriptElementType.PLACE, False)),
        ("Ambiance.", (ScriptElementType.SOUND_DESIGN, False)),  # no place named
        ("(Bruit de pont qui s'abaisse)", (ScriptElementType.SOUND_DESIGN, False)),  # a drawbridge, not a place
        ("(Tyfus descend les escaliers de la taverne)", (ScriptElementType.INDICATION, False)),  # no sound design
    ],
)
def test_a_sound_design_line_naming_a_place_is_a_place(direction, expected):
    assert classify_direction_text(direction) == expected
