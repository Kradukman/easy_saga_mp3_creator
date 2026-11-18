from easy_saga.core.episode.script.character_rename import contains_name, rename_names_in_text
from easy_saga.core.episode.script.name_matching import (
    add_missing_names,
    build_whole_word_pattern,
    name_key,
    remove_accents,
)
from easy_saga.core.episode.script.text_format import episode_formatting_from_json


def test_accents_case_and_spaces_never_make_two_names_differ():
    assert name_key("Élise") == name_key("elise")
    assert name_key("  Élève   1 ") == "eleve 1"
    assert name_key("Mike  powel") == name_key("MIKE POWEL")


def test_remove_accents_keeps_the_case():
    assert remove_accents("Élève à Noël") == "Eleve a Noel"


def test_whole_word_pattern_ignores_accents_case_and_spaces():
    name_pattern = build_whole_word_pattern(("Elise Martin",))
    assert name_pattern.search("Puis ÉLISE  MARTIN entre").group(0) == "ÉLISE  MARTIN"
    assert name_pattern.search("élise martin") is not None


def test_whole_word_pattern_finds_no_name_inside_a_longer_word():
    assert build_whole_word_pattern(("AL",)).search("ALINE") is None
    assert build_whole_word_pattern(("AL",)).search("AL (off)") is not None


def test_whole_word_pattern_tries_the_longest_name_first():
    assert build_whole_word_pattern(("Joe", "Joe Black")).search("JOE BLACK").group(0) == "JOE BLACK"


def test_whole_word_pattern_without_names_finds_nothing():
    assert build_whole_word_pattern(("", "  ")).search("anything") is None


def test_rename_and_contains_ignore_accents():
    assert contains_name("ÉLISE (off)", "Elise")
    assert rename_names_in_text("ÉLISE (off)", ("Elise",), "Margot") == "MARGOT (off)"


def test_character_formats_saved_with_accented_keys_are_found_by_the_new_key():
    formatting = episode_formatting_from_json({"character_formats": {"élise": {"is_bold": True}}})

    assert name_key("Elise") in formatting.character_formats


def test_missing_names_are_added_once_after_the_names():
    assert add_missing_names(("Joe", "Élise"), ["elise", "Tom", "TOM", "Ana"]) == ("Joe", "Élise", "Tom", "Ana")
