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
    assert classify_direction_text("[porte]") == (ScriptElementType.INDICATION, True)
    assert classify_direction_text("(hurlant)", is_standalone=False) == (ScriptElementType.INDICATION, False)
