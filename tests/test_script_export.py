"""Tests for the parts of a script to export: scenes, a character's lines."""

from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_export import (
    CharacterExportMode,
    list_scene_titles,
    select_character_elements,
    select_scene_elements,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type

ELEMENTS = [
    ScriptElement(Type.SCENE, "SCENE 1"),
    ScriptElement(Type.CHARACTER, "JOE"),
    ScriptElement(Type.DIALOG, "Salut."),
    ScriptElement(Type.CHARACTER, "LALA"),
    ScriptElement(Type.INDICATION, "riant", is_in_speech=True),
    ScriptElement(Type.DIALOG, "Bonjour Joe."),
    ScriptElement(Type.SCENE, "SCENE 2"),
    ScriptElement(Type.SOUND_DESIGN, "Porte"),
    ScriptElement(Type.CHARACTER, "MIKE"),
    ScriptElement(Type.DIALOG, "Hé !"),
    ScriptElement(Type.SCENE, "SCENE 3"),
    ScriptElement(Type.CHARACTER, "JOE + LALA"),
    ScriptElement(Type.DIALOG, "Ensemble !"),
]
SPEAKERS = [
    (),
    ("Joe",),
    ("Joe",),
    ("Lala",),
    ("Lala",),
    ("Lala",),
    (),
    (),
    ("Mike",),
    ("Mike",),
    (),
    ("Joe", "Lala"),
    ("Joe", "Lala"),
]


def _texts(script_elements: list[ScriptElement]) -> list[str]:
    return [script_element.text for script_element in script_elements]


def test_chosen_scenes_are_exported_in_order():
    assert list_scene_titles(ELEMENTS) == ["SCENE 1", "SCENE 2", "SCENE 3"]
    assert _texts(select_scene_elements(ELEMENTS, [2, 1])) == [
        "SCENE 2",
        "Porte",
        "MIKE",
        "Hé !",
        "SCENE 3",
        "JOE + LALA",
        "Ensemble !",
    ]


def test_a_character_s_speeches_come_with_their_scene_headings():
    lala_elements = select_character_elements(ELEMENTS, SPEAKERS, "Lala", CharacterExportMode.SPEECHES_WITH_SCENES)

    assert _texts(lala_elements) == ["SCENE 1", "LALA", "riant", "Bonjour Joe.", "SCENE 3", "JOE + LALA", "Ensemble !"]


def test_the_line_before_each_speech_can_come_too():
    mike_elements = select_character_elements(ELEMENTS, SPEAKERS, "Mike", CharacterExportMode.WITH_LINE_BEFORE)
    lala_elements = select_character_elements(ELEMENTS, SPEAKERS, "Lala", CharacterExportMode.WITH_LINE_BEFORE)

    assert _texts(mike_elements) == ["SCENE 1", "LALA", "Bonjour Joe.", "SCENE 2", "MIKE", "Hé !"]
    assert _texts(lala_elements)[:5] == ["SCENE 1", "JOE", "Salut.", "LALA", "riant"]


def test_dialog_only_keeps_the_words_as_plain_paragraphs():
    joe_elements = select_character_elements(ELEMENTS, SPEAKERS, "Joe", CharacterExportMode.DIALOG_ONLY)

    assert _texts(joe_elements) == ["Salut.", "Ensemble !"]
    assert {script_element.element_type for script_element in joe_elements} == {Type.INDICATION}
