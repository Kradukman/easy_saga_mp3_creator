"""A sound's file name in English words: French through the glossary, English as is, codes dropped."""

from pathlib import Path

import pytest

from easy_saga.core.application.sound_library.file_name_words import get_name_words
from easy_saga.core.application.sound_library.sound_glossary import parse_user_glossary

LIBRARY = Path("/Sons")


@pytest.mark.parametrize(
    ("relative_path", "expected_words"),
    [
        ("neige/pas_neige_01.aif", ("footsteps", "snow")),
        ("portes/porte_grincement_02.aif", ("door", "creak")),
        ("portes/couvercle_01.aif", ("lid", "door")),  # the folder's word after the file's
        ("Ambiances_01/salle_op_amb_01.aif", ("operating room", "ambience")),
        ("divers_01/machine_a_cafe_01.aif", ("coffee machine",)),  # "divers": a generic folder
        ("Fenêtre_Fermée.wav", ("window", "closed")),  # accents folded
        ("arrow_hit.wav", ("arrow", "hit")),
        ("doorSlam_Heavy.wav", ("door", "slam", "heavy")),  # camelCase cut
        ("FORT3.WAV", ("fort",)),  # an English name: "fort" is not French "loud" here
        ("xd3434.aif", ()),
        ("01-261121_2241.wav", ()),
    ],
)
def test_name_words(relative_path, expected_words):
    assert get_name_words(LIBRARY / relative_path, LIBRARY, {}).words == expected_words


def test_the_phrase_is_the_file_names_words():
    name_words = get_name_words(LIBRARY / "neige" / "pas_neige_01.aif", LIBRARY, {})
    assert name_words.phrase == "footsteps snow"
    assert name_words.is_meaningful()
    assert not get_name_words(LIBRARY / "xd3434.aif", LIBRARY, {}).is_meaningful()


def test_the_users_glossary_adds_and_replaces_words():
    user_glossary = parse_user_glossary("Couvercle = pot lid\nbidule = gadget\nno equal sign\n = nothing")
    assert user_glossary == {"couvercle": "pot lid", "bidule": "gadget"}
    assert get_name_words(LIBRARY / "bidule_couvercle.wav", LIBRARY, user_glossary).words == ("gadget", "pot lid")
