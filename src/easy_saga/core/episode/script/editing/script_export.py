"""Parts of a script to export: some scenes, or the lines of one character.

Works on the editor's elements. A scene is a Scene line and everything after it until the next one.
A speech is a Character line (the cue) and the lines that follow while the same speech goes on;
who says each element comes from the analysis (`speakers_by_element`), so merged or split names count.
"""

from dataclasses import dataclass
from enum import Enum

from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import is_cue_type, is_dialog_type, is_scene_heading_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType


class CharacterExportMode(Enum):
    """What a character's export holds."""

    SPEECHES_WITH_SCENES = "speeches_with_scenes"  # their speeches, with the heading of each scene they speak in
    WITH_LINE_BEFORE = "with_line_before"  # the same, with the end of the speech just before (their cue to answer)
    DIALOG_ONLY = "dialog_only"  # only the words they say, one paragraph each


@dataclass(frozen=True)
class _Speech:
    first_index: int
    last_index: int  # included
    speakers: tuple[str, ...]


def list_scene_titles(script_elements: list[ScriptElement]) -> list[str]:
    """The title of each scene, in order (scene numbers are positions in this list)."""
    return [element.text for element in script_elements if is_scene_heading_type(element.element_type)]


def select_scene_elements(script_elements: list[ScriptElement], scene_numbers: list[int]) -> list[ScriptElement]:
    """The elements of the chosen scenes (numbers from `list_scene_titles`), in reading order."""
    chosen_numbers = set(scene_numbers)
    selected_elements = []
    scene_number = -1
    for script_element in script_elements:
        if is_scene_heading_type(script_element.element_type):
            scene_number += 1
        if scene_number in chosen_numbers:
            selected_elements.append(script_element)
    return selected_elements


def select_character_elements(
    script_elements: list[ScriptElement],
    speakers_by_element: list[tuple[str, ...]],
    character_name: str,
    mode: CharacterExportMode,
) -> list[ScriptElement]:
    """The character's lines, as the mode says (a speech shared with others counts)."""
    speeches = _list_speeches(script_elements, speakers_by_element)
    chosen_speech_positions = [
        position for position, speech in enumerate(speeches) if character_name in speech.speakers
    ]
    if mode == CharacterExportMode.DIALOG_ONLY:
        return [
            ScriptElement(ScriptElementType.INDICATION, script_elements[element_index].text)
            for position in chosen_speech_positions
            for element_index in range(speeches[position].first_index, speeches[position].last_index + 1)
            if is_dialog_type(script_elements[element_index].element_type)
        ]
    selected_indexes: set[int] = set()
    for position in chosen_speech_positions:
        speech = speeches[position]
        selected_indexes.update(range(speech.first_index, speech.last_index + 1))
        is_after_another_speaker = position > 0 and position - 1 not in chosen_speech_positions
        if mode == CharacterExportMode.WITH_LINE_BEFORE and is_after_another_speaker:
            previous_speech = speeches[position - 1]
            selected_indexes.update({previous_speech.first_index, previous_speech.last_index})
    selected_indexes.update(_list_scene_heading_indexes(script_elements, selected_indexes))
    return [script_elements[element_index] for element_index in sorted(selected_indexes)]


def _list_speeches(script_elements: list[ScriptElement], speakers_by_element: list[tuple[str, ...]]) -> list[_Speech]:
    """Each speech: from a cue to the last line said with it (directions inside the speech included)."""
    speeches = []
    current_speech: _Speech | None = None
    for element_index, script_element in enumerate(script_elements):
        speakers = speakers_by_element[element_index] if element_index < len(speakers_by_element) else ()
        if is_cue_type(script_element.element_type):
            current_speech = _Speech(element_index, element_index, speakers)
            speeches.append(current_speech)
        elif current_speech is not None and speakers and speakers == current_speech.speakers:
            speeches[-1] = current_speech = _Speech(current_speech.first_index, element_index, speakers)
        else:
            current_speech = None
    return speeches


def _list_scene_heading_indexes(script_elements: list[ScriptElement], selected_indexes: set[int]) -> set[int]:
    """The heading of each scene that has a selected element."""
    heading_indexes = set()
    current_heading_index: int | None = None
    for element_index, script_element in enumerate(script_elements):
        if is_scene_heading_type(script_element.element_type):
            current_heading_index = element_index
        elif element_index in selected_indexes and current_heading_index is not None:
            heading_indexes.add(current_heading_index)
    return heading_indexes
