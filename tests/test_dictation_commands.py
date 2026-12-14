"""Tests of the Livetyping phrases read as script lines, with the default cues and the user's."""

from easy_saga.core.episode.script.editing.dictation_commands import (
    DictatedLine,
    build_dictation_prompt,
    parse_dictation,
)
from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.episode.script.editing.dictation_cues import (
    DictationCues,
    LanguageCues,
    build_default_dictation_cues,
)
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


def test_a_cue_of_the_user_starts_its_line() -> None:
    perso_cues = DictationCues(
        {FRENCH: LanguageCues({ScriptElementType.CHARACTER: ("perso",), ScriptElementType.DIALOG: ("dialogue",)})}
    )
    assert parse_dictation("Perso Joe. Dialogue salut.", perso_cues) == [
        DictatedLine(ScriptElementType.CHARACTER, "Joe"),
        DictatedLine(ScriptElementType.DIALOG, "Salut."),
    ]
    assert parse_dictation("type character Joe", perso_cues) == [DictatedLine(None, "type character Joe")]


def test_a_known_character_and_a_speaker_cue_start_its_dialog() -> None:
    assert parse_dictation("Joe says hello bastards", character_names=("Joe", "Kévin")) == [
        DictatedLine(ScriptElementType.CHARACTER, "Joe"),
        DictatedLine(ScriptElementType.DIALOG, "Hello bastards"),
    ]
    assert parse_dictation("Ok. kevin dit on y va !", character_names=("Joe", "Kévin")) == [
        DictatedLine(None, "Ok."),
        DictatedLine(ScriptElementType.CHARACTER, "Kévin"),  # spelled as in the script
        DictatedLine(ScriptElementType.DIALOG, "On y va !"),
    ]


def test_a_name_of_several_words_before_a_speaker_cue() -> None:
    assert parse_dictation("Mère Michel dit bonjour", character_names=("Michel", "Mère Michel")) == [
        DictatedLine(ScriptElementType.CHARACTER, "Mère Michel"),
        DictatedLine(ScriptElementType.DIALOG, "Bonjour"),
    ]


def test_a_speaker_cue_after_an_unknown_word_depends_on_the_users_choice() -> None:
    known_only = build_default_dictation_cues()
    any_name = DictationCues(known_only.cues_by_language, is_any_name_speaker=True)
    assert parse_dictation("Elle dit non.", known_only, ("Joe",)) == [DictatedLine(None, "Elle dit non.")]
    assert parse_dictation("Elle dit non.", any_name, ("Joe",)) == [
        DictatedLine(ScriptElementType.CHARACTER, "Elle"),
        DictatedLine(ScriptElementType.DIALOG, "Non."),
    ]


def test_only_the_cues_of_the_language_spoken_are_used() -> None:
    assert parse_dictation("type personnage Joe", language=ENGLISH) == [DictatedLine(None, "type personnage Joe")]
    assert parse_dictation("type character Joe", language=ENGLISH) == [DictatedLine(ScriptElementType.CHARACTER, "Joe")]
    assert parse_dictation("type personnage Joe", language=FRENCH) == [DictatedLine(ScriptElementType.CHARACTER, "Joe")]
    assert parse_dictation("Joe dit salut", character_names=("Joe",), language=ENGLISH) == [
        DictatedLine(None, "Joe dit salut")
    ]


def test_the_prompt_holds_only_the_cues_of_the_language_spoken() -> None:
    english_prompt = build_dictation_prompt(build_default_dictation_cues(), ("Joe",), ENGLISH)
    assert "Type character Joe." in english_prompt and "Joe says…" in english_prompt
    assert "personnage" not in english_prompt and " dit" not in english_prompt


def test_the_prompt_holds_the_cues_and_the_names() -> None:
    prompt = build_dictation_prompt(build_default_dictation_cues(), ("Marguerite", "Kévin"))
    assert "Type scene Marguerite." in prompt and "Marguerite says…" in prompt
    assert prompt.endswith("Marguerite, Kévin.")
