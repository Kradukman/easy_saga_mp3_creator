"""The built-in French → English glossary: its data file, French forms, script directions in English."""

import re
import time

import pytest

from easy_saga.core.application.sound_library.file_name_words import get_text_words
from easy_saga.core.application.sound_library.sound_glossary import (
    BUILT_IN_GLOSSARY_PATH,
    french_word_forms,
    load_built_in_glossary,
)


def test_the_data_file_is_clean_and_large():
    keys = []
    for line in BUILT_IN_GLOSSARY_PATH.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            french, separator, _english = line.partition("\t")
            assert separator, line
            keys.append(french)
    assert len(keys) == len(set(keys))  # no key twice: one meaning per word
    assert all(re.fullmatch(r"[a-z]+( [a-z]+)*", key) for key in keys)  # folded as file names are cut
    assert len(keys) > 1500


def test_it_loads_fast():
    load_built_in_glossary.cache_clear()
    started = time.perf_counter()
    glossary = load_built_in_glossary()
    assert time.perf_counter() - started < 0.05
    assert glossary["decollage"] == "takeoff" and glossary["bruit"] == ""


@pytest.mark.parametrize(
    ("word", "expected_form"),
    [("courent", "courir"), ("decolle", "decoller"), ("fermees", "fermer"), ("lasers", "laser"), ("chevaux", "cheval")],
)
def test_french_forms_lead_back_to_the_entry(word, expected_form):
    assert expected_form in french_word_forms(word)
    assert french_word_forms("pas")[0] == "pas"


@pytest.mark.parametrize(
    ("direction", "expected_words"),
    [  # the sound-design lines of the user's episode Tasheman08
        ("bruit électrique", ("electric",)),
        ("porte", ("door",)),  # a French direction: not the English word "porte"
        ("coup", ("hit",)),
        ("bruit : pas, échelle, cockpit, décollage", ("footsteps", "ladder", "cockpit", "takeoff")),
        ("ils courent + lasers", ("running", "lasers")),
        ("décolage", ("takeoff",)),  # a typo, one letter away
        ("bruit : atterrissage + pas", ("landing", "footsteps")),
        ("débranche", ("unplugged",)),
        ("coup de feu au loin", ("gunshot", "distant")),
        ("reload gun", ("reload", "gun")),
    ],
)
def test_script_directions_in_english(direction, expected_words):
    assert get_text_words(direction, {}) == expected_words
