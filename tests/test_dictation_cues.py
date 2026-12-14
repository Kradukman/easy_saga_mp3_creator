"""The dictation cues: their defaults in each language, a cell's text, how they are saved, and the cues saved before
they had a language."""

import json

from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.episode.script.editing.dictation_cues import (
    DictationCues,
    LanguageCues,
    build_default_dictation_cues,
    dictation_cues_from_json,
    dictation_cues_to_json,
    join_cues,
    list_dictated_types,
    split_cue_text,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType

CHARACTER, SCENE, NOTE = ScriptElementType.CHARACTER, ScriptElementType.SCENE, ScriptElementType.NOTE


def test_each_language_has_its_own_default_cues():
    default_cues = build_default_dictation_cues()
    english, french = default_cues.get_language_cues(ENGLISH), default_cues.get_language_cues(FRENCH)
    assert english.list_cues(CHARACTER) == ("type character",)
    assert french.list_cues(CHARACTER) == ("type personnage",)
    assert "type bruitage" in french.list_cues(ScriptElementType.SOUND_DESIGN)
    assert "type bruitage" not in english.list_cues(ScriptElementType.SOUND_DESIGN)
    assert (english.speaker_cues, french.speaker_cues) == (("says",), ("dit",))
    assert not default_cues.is_any_name_speaker
    assert ScriptElementType.FRONT_MATTER not in list_dictated_types()  # no spoken name: never dictated


def test_a_language_not_known_yet_uses_the_cues_of_both():
    every_cue = build_default_dictation_cues().get_language_cues(None)
    assert every_cue.list_cues(CHARACTER) == ("type character", "type personnage")
    assert every_cue.list_cues(NOTE) == ("type note",)  # the same cue in both: once
    assert every_cue.speaker_cues == ("says", "dit")


def test_a_cell_holds_the_cues_separated_by_commas():
    assert split_cue_text(" perso, type character,, perso ") == ("perso", "type character")
    assert join_cues(("perso", "type character")) == "perso, type character"


def test_the_users_cues_are_saved_and_read_back():
    default_cues = build_default_dictation_cues()
    french = default_cues.get_language_cues(FRENCH)
    users_french = LanguageCues({**french.cues_by_type, CHARACTER: ("perso",), NOTE: ()}, ("raconte",))
    users_cues = DictationCues(
        {**default_cues.cues_by_language, FRENCH: users_french},
        is_any_name_speaker=True,
    )
    assert dictation_cues_from_json(dictation_cues_to_json(users_cues)) == users_cues


def test_what_is_missing_or_broken_gets_its_defaults():
    default_cues = build_default_dictation_cues()
    assert dictation_cues_from_json("") == default_cues
    assert dictation_cues_from_json("{not json") == default_cues
    partly_saved = dictation_cues_from_json('{"languages": {"fr": {"cues": {"character": ["perso"], "dialog": 3}}}}')
    french = partly_saved.get_language_cues(FRENCH)
    assert french.list_cues(CHARACTER) == ("perso",)
    assert french.list_cues(ScriptElementType.DIALOG) == ("type dialogue",)
    assert french.speaker_cues == ("dit",)
    assert partly_saved.get_language_cues(ENGLISH) == default_cues.get_language_cues(ENGLISH)


def _read_old_cues(cues_by_type: dict, speaker_cues: list) -> DictationCues:
    """Cues saved before they had a language: one list per type."""
    return dictation_cues_from_json(json.dumps({"cues": cues_by_type, "speaker_cues": speaker_cues}))


def test_old_default_cues_go_to_their_language():
    old_cues = _read_old_cues(
        {"character": ["type character", "type personnage"], "scene": ["type scene", "type sequence"]}, ["says", "dit"]
    )
    english, french = old_cues.get_language_cues(ENGLISH), old_cues.get_language_cues(FRENCH)
    assert english.list_cues(CHARACTER) == ("type character",)
    assert french.list_cues(CHARACTER) == ("type personnage",)
    assert french.list_cues(SCENE) == ("type scène", "type séquence")  # spelt as the French defaults
    assert (english.speaker_cues, french.speaker_cues) == (("says",), ("dit",))


def test_the_users_own_old_cues_go_to_both_languages():
    old_cues = _read_old_cues({"character": ["perso", "type personnage"], "note": []}, ["raconte"])
    english, french = old_cues.get_language_cues(ENGLISH), old_cues.get_language_cues(FRENCH)
    assert english.list_cues(CHARACTER) == ("perso",)
    assert french.list_cues(CHARACTER) == ("perso", "type personnage")
    assert english.list_cues(NOTE) == french.list_cues(NOTE) == ()  # all removed: still none
    assert english.speaker_cues == french.speaker_cues == ("raconte",)
    assert english.list_cues(ScriptElementType.DIALOG) == ("type dialog",)  # not saved: the defaults
