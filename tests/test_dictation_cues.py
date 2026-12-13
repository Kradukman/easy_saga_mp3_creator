"""The dictation cues: their defaults from the line type catalog, a cell's text, and how they are saved."""

from easy_saga.core.episode.script.editing.dictation_cues import (
    DictationCues,
    build_default_dictation_cues,
    dictation_cues_from_json,
    dictation_cues_to_json,
    join_cues,
    list_dictated_types,
    split_cue_text,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType


def test_the_defaults_are_type_and_each_spoken_name_in_english_and_french():
    default_cues = build_default_dictation_cues()
    assert default_cues.list_cues(ScriptElementType.CHARACTER) == ("type character", "type personnage")
    assert "type bruitage" in default_cues.list_cues(ScriptElementType.SOUND_DESIGN)
    assert default_cues.speaker_cues == ("says", "dit")
    assert not default_cues.is_any_name_speaker
    assert ScriptElementType.FRONT_MATTER not in list_dictated_types()  # no spoken name: never dictated


def test_a_cell_holds_the_cues_separated_by_commas():
    assert split_cue_text(" perso, type character,, perso ") == ("perso", "type character")
    assert join_cues(("perso", "type character")) == "perso, type character"


def test_the_users_cues_are_saved_and_read_back():
    default_cues = build_default_dictation_cues()
    users_cues = DictationCues(
        {**default_cues.cues_by_type, ScriptElementType.CHARACTER: ("perso",), ScriptElementType.NOTE: ()},
        ("raconte",),
        is_any_name_speaker=True,
    )
    assert dictation_cues_from_json(dictation_cues_to_json(users_cues)) == users_cues


def test_what_is_missing_or_broken_gets_its_defaults():
    default_cues = build_default_dictation_cues()
    assert dictation_cues_from_json("") == default_cues
    assert dictation_cues_from_json("{not json") == default_cues
    partly_saved = dictation_cues_from_json('{"cues": {"character": ["perso"], "dialog": 3}}')
    assert partly_saved.list_cues(ScriptElementType.CHARACTER) == ("perso",)
    assert partly_saved.list_cues(ScriptElementType.DIALOG) == default_cues.list_cues(ScriptElementType.DIALOG)
    assert partly_saved.speaker_cues == ("says", "dit")
