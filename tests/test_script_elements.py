"""Tests for the editor's element model, and Fountain writing and reading."""

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.editing.script_elements import (
    InlineSegment,
    ScriptElement,
    analyze_script_elements,
    build_script_elements,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.script_overview import compute_character_stats
from script_elements_fixtures import EDITED_ELEMENTS, _write_script

INLINE_SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "(Explosions en fond)",
        "NELI -- Par ici ! (hurlant) Vite !",
        "MERE, essoufflee -- Oh non.",
        "KERGAN -- Allez.",
        "NELI -- On y va.",
        "MERE -- Attends.",
        "KERGAN -- Go.",
        "NELI -- Encore.",
        "MERE -- Oui.",
        "KERGAN -- Partons.",
    ]
)


def test_imported_cue_lines_become_character_direction_and_dialog(tmp_path):
    analyzed_script = analyze_script(_write_script(tmp_path, "hangar.txt", INLINE_SCRIPT_TEXT))
    script_elements = build_script_elements(analyzed_script)
    assert script_elements[:6] == [
        ScriptElement(Type.SCENE, "SEQUENCE 01"),
        ScriptElement(Type.SOUND_DESIGN, "Explosions en fond"),  # no keyword: the glossary hears explosions
        ScriptElement(Type.CHARACTER, "NELI"),
        ScriptElement(
            Type.DIALOG, "Par ici ! (hurlant) Vite !", inline_segments=(InlineSegment(10, 19, Type.INDICATION),)
        ),
        ScriptElement(Type.CHARACTER, "MERE"),
        ScriptElement(Type.INDICATION, "essoufflee", is_in_speech=True),
    ]


def test_elements_are_analyzed_without_guessing(tmp_path):
    analyzed_script = analyze_script_elements(EDITED_ELEMENTS, tmp_path / "new.fountain")
    assert analyzed_script.character_names == ("Kergan", "Neli")
    lines_by_name = {stats.name: stats.spoken_line_count for stats in compute_character_stats(analyzed_script)}
    assert lines_by_name == {"Neli": 1, "Kergan": 1}  # one speech each
    # The direction between speeches belongs to nobody.
    assert analyzed_script.classified_lines[7].speaker_name == ""
    assert analyzed_script.classified_lines[5].speaker_name == "Neli"
