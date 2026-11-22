"""An analyzed script saved in the project as JSON: its lines and their formatted runs."""

from pathlib import Path

from easy_saga.core.episode.script.editing.script_elements import (
    ScriptElement,
    analyze_script_elements,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import (
    FormatRun,
)
from easy_saga.core.project.analyzed_script_json import loaded_script_from_json, loaded_script_to_json
from text_format_fixtures import BOLD_RED


def test_the_format_runs_of_a_line_are_saved_with_the_script():
    elements = [ScriptElement(Type.CHARACTER, "Tyfus", format_runs=(FormatRun(0, 3, BOLD_RED),))]
    loaded_script = analyze_script_elements(elements, Path("episode.fountain")).loaded_script

    assert loaded_script_from_json(loaded_script_to_json(loaded_script)) == loaded_script
