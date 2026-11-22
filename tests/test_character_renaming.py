"""Renaming a character in an episode: its cues rewritten, its speech relations and merged names kept."""

from pathlib import Path

from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.script_structure import SpeechRelation
from script_tab_fixtures import (
    _list_cue_texts,
    _open_script_with_scenes,
)


def test_renaming_a_character_rewrites_its_cues_and_keeps_the_speech_relations(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.rename_character("Thuna", "Thunia")  # the script is now edited: one line per element
    first_thuna_line = _list_cue_texts(script_tab).index("Thunia") * 2 + 1  # SEQUENCE 01, then cue/dialog pairs
    edited_lines = script_tab.get_episode().rule_based_script.loaded_script.lines
    assert edited_lines[first_thuna_line].text == "Thunia"
    script_tab.corrections.change_structure(
        script_tab.get_episode().structure_decisions.with_speech_relation(
            first_thuna_line, edited_lines[first_thuna_line].text, SpeechRelation.INTERJECTION
        )
    )

    script_tab.rename_character("Thunia", "Thuna")

    assert _list_cue_texts(script_tab)[:3] == ["Tyfus", "Thuna", "Tyfus"]
    assert script_tab.get_episode().structure_decisions.speech_relations[0][1:] == (
        "Thuna",
        SpeechRelation.INTERJECTION,
    )
    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]


def test_renaming_a_character_also_rewrites_the_names_merged_into_it(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.corrections.change_character_decisions(CharacterDecisions().with_merge("Thuna", "Tyfus"))

    script_tab.rename_character("Tyfus", "Tyfius")

    assert set(_list_cue_texts(script_tab)) == {"Tyfius"}


def test_a_merged_name_whose_cues_are_gone_is_a_new_character_when_typed_again(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.corrections.change_character_decisions(CharacterDecisions().with_merge("Thuna", "Tyfus"))
    script_tab.rename_character("Tyfus", "Tyfus")  # rewrites the merged Thuna cues: no Thuna written any more
    assert script_tab.get_episode().character_decisions.merged_names == ()

    script_tab.reassign_cue_lines([1], "Thuna")

    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]
