"""Tests of the Livetyping phrases read as script lines."""

from easy_saga.core.episode.script.editing.dictation_commands import DictatedLine, parse_dictation
from easy_saga.core.episode.script.script_element_type import ScriptElementType


def test_english_example_gives_a_character_then_a_dialog() -> None:
    assert parse_dictation("type Character Joe. type Dialog Hello guys") == [
        DictatedLine(ScriptElementType.CHARACTER, "Joe"),
        DictatedLine(ScriptElementType.DIALOG, "Hello guys"),
    ]


def test_french_example_gives_a_character_then_a_dialog() -> None:
    assert parse_dictation("Type Personnage Joe. Type dialogue Salut les gars.") == [
        DictatedLine(ScriptElementType.CHARACTER, "Joe"),
        DictatedLine(ScriptElementType.DIALOG, "Salut les gars."),
    ]


def test_words_before_any_command_continue_the_current_line() -> None:
    assert parse_dictation("Ça va ? Type personnage Léa") == [
        DictatedLine(None, "Ça va ?"),
        DictatedLine(ScriptElementType.CHARACTER, "Léa"),
    ]


def test_type_followed_by_another_word_is_ordinary_words() -> None:
    assert parse_dictation("C'est pas mon type de fille.") == [DictatedLine(None, "C'est pas mon type de fille.")]


def test_accents_case_and_punctuation_around_the_name_are_ignored() -> None:
    assert parse_dictation("TYPE SCÈNE, la taverne.") == [DictatedLine(ScriptElementType.SCENE, "La taverne")]
    assert parse_dictation("Type personnage : Joe.") == [DictatedLine(ScriptElementType.CHARACTER, "Joe")]


def test_the_longest_name_wins() -> None:
    assert parse_dictation("type sound design a door slams") == [
        DictatedLine(ScriptElementType.SOUND_DESIGN, "A door slams")
    ]
    assert parse_dictation("type lieu et ambiance taverne") == [DictatedLine(ScriptElementType.PLACE, "Taverne")]


def test_a_command_without_words_starts_an_empty_line() -> None:
    assert parse_dictation("Type personnage.") == [DictatedLine(ScriptElementType.CHARACTER, "")]


def test_a_phrase_without_words_gives_nothing() -> None:
    assert parse_dictation(" . ") == []
