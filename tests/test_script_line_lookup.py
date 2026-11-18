from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.script_line_lookup import ScriptLineLookup
from easy_saga.core.episode.script.script_structure import StructureDecisions, build_script_structure

# Lines: 0 scene, 1 empty, 2 JOE, 3 dialog, 4 empty, 5 NELI, 6 dialog. Elements skip the empty lines.
_SCRIPT_TEXT = "INT. HANGAR - NUIT\n\nJOE\nBonjour.\n\nNELI\nSalut ! (elle sourit)\n"


def _build_lookup(tmp_path: Path, is_text_edited: bool = False) -> ScriptLineLookup:
    script_path = tmp_path / "episode.fountain"
    script_path.write_text(_SCRIPT_TEXT, encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    return ScriptLineLookup(
        analyzed_script, build_script_structure(analyzed_script, StructureDecisions()), is_text_edited
    )


def test_cue_lines_speakers_and_speeches(tmp_path: Path):
    line_lookup = _build_lookup(tmp_path)

    assert line_lookup.is_cue_line(5) and not line_lookup.is_cue_line(6)
    assert line_lookup.list_speakers([3, 6, 2]) == ["JOE", "NELI"]
    assert line_lookup.find_cue_line_of(6) == 5
    assert line_lookup.get_first_speaker(99) == ""


def test_lines_and_editor_elements_match_both_ways(tmp_path: Path):
    line_lookup = _build_lookup(tmp_path)

    assert line_lookup.line_to_element(5) == 3
    assert line_lookup.line_to_element(4) == 3  # an empty line: the next element
    assert line_lookup.element_to_line(3) == 5
    assert line_lookup.element_to_line_position(4, 8) == (6, 8)
    assert line_lookup.element_to_line_position(9, 0) is None
    assert line_lookup.move_ranges_to_elements([HighlightRange(5, 0, 4, "#ff0000")])[0].line_index == 3
    assert line_lookup.find_cue_element_indexes([2, 5]) == [1, 3]


def test_once_edited_lines_are_elements(tmp_path: Path):
    edited_lookup = _build_lookup(tmp_path, is_text_edited=True)

    assert edited_lookup.line_to_element(5) == 5
    assert edited_lookup.element_to_line_position(5, 3) == (5, 3)
