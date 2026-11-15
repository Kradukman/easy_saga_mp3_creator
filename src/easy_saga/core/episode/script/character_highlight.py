"""Character highlight in the script: which color each selected character gets, and where it shows.

The user selects characters in the Script navigator; their names on the cue lines are colored.
A character may have its own color (saved in the project); the others take the numbered
"selection slot" colors (application preferences), the first slot not already used.
"""

import re
from dataclasses import dataclass, replace

from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.script_element_type import ScriptElementType

# Light colors, readable behind black text, distinct from each other. Selection 1 is yellow.
DEFAULT_SLOT_COLORS = (
    "#ffe066",  # yellow
    "#8ce99a",  # green
    "#74c0fc",  # blue
    "#faa2c1",  # pink
    "#ffc078",  # orange
    "#b197fc",  # violet
    "#66d9e8",  # cyan
    "#c0eb75",  # lime
    "#ffa8a8",  # salmon
    "#ced4da",  # grey
)


@dataclass(frozen=True)
class HighlightRange:
    """A part of a script line to show with a background color.

    Attributes:
        line_index: Line in the script.
        start, end: Characters of the line text (Python slice convention).
        color: Background color, "#rrggbb".
        text_color: Color of the text on it (black: readable on the light highlight colors).
    """

    line_index: int
    start: int
    end: int
    color: str
    text_color: str = "#000000"


def assign_highlight_colors(
    selected_names: list[str],
    own_colors: dict[str, str],
    slot_colors: list[str],
    previous_colors: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return the color of each selected character.

    Args:
        selected_names: The selected characters, in the order they were selected.
        own_colors: Character name -> color the user chose for that character (selected or not).
        slot_colors: The selection slot colors (slot 1 first); must not be empty.
        previous_colors: The colors given before this change: a character still selected keeps
            its slot color, so colors do not jump when another character is unselected.

    A character with its own color keeps it; each other one, in selection order, takes the first
    slot color that is nobody's own color and that no selected character uses yet. When every slot
    is taken, the slots are reused in turn.
    """
    previous_colors = previous_colors or {}
    colors_by_name = {name: own_colors[name] for name in selected_names if own_colors.get(name)}
    # Own colors are reserved for their characters, even when those are not selected.
    taken_colors = {color for color in own_colors.values() if color}
    for name in selected_names:
        previous_color = previous_colors.get(name)
        is_kept = previous_color in slot_colors and previous_color not in taken_colors
        if name not in colors_by_name and is_kept:
            colors_by_name[name] = previous_color
            taken_colors.add(previous_color)
    names_without_color = [name for name in selected_names if name not in colors_by_name]
    for reuse_index, name in enumerate(names_without_color):
        colors_by_name[name] = _find_free_slot_color(slot_colors, taken_colors, reuse_index)
        taken_colors.add(colors_by_name[name])
    return {name: colors_by_name[name] for name in selected_names}


def list_cue_highlight_ranges(analyzed_script: AnalyzedScript, colors_by_name: dict[str, str]) -> list[HighlightRange]:
    """Return the ranges to color: the selected characters' names on the cue lines, in reading order.

    On a cue shared by several selected characters ("JOE + MIKE"), each name gets its own color.
    A name not written as such in the cue (a typo merged by the user, a group line) gets an equal
    part of the cue.
    """
    if not colors_by_name:
        return []
    script_lines = analyzed_script.loaded_script.lines
    highlight_ranges = []
    for classified_line in analyzed_script.classified_lines:
        selected_speakers = [name for name in classified_line.speaker_names if name in colors_by_name]
        cue_segment = find_cue_segment(classified_line)
        if not selected_speakers or cue_segment is None:
            continue
        cue_text = script_lines[classified_line.line_index].text[cue_segment.start : cue_segment.end]
        for name, start, end in _locate_names_in_cue(cue_text, selected_speakers):
            highlight_ranges.append(
                HighlightRange(classified_line.line_index, cue_segment.start + start, cue_segment.start + end, colors_by_name[name])
            )
    return highlight_ranges


def find_next_cue_line(analyzed_script: AnalyzedScript, character_name: str, after_line_index: int) -> int | None:
    """The first cue line of the character after `after_line_index`, else its first one (wrap); None without cues."""
    cue_line_indexes = [
        classified_line.line_index
        for classified_line in analyzed_script.classified_lines
        if character_name in classified_line.speaker_names and find_cue_segment(classified_line) is not None
    ]
    later_line_indexes = [line_index for line_index in cue_line_indexes if line_index > after_line_index]
    if later_line_indexes:
        return later_line_indexes[0]
    return cue_line_indexes[0] if cue_line_indexes else None


def move_ranges_to_elements(
    highlight_ranges: list[HighlightRange], element_positions: list[tuple[int, int]]
) -> list[HighlightRange]:
    """The same ranges for the editor: `line_index` becomes the element index, offsets are in the element text.

    Args:
        element_positions: For each editor element, (source line index, start of its text in the line),
            as `list_element_source_positions` gives them. A line may hold several elements
            ("Joe - Salut." is a cue element and a dialog element): a range goes to the element it starts in.
    """
    elements_by_line_index: dict[int, list[tuple[int, int]]] = {}
    for element_index, (line_index, element_start) in enumerate(element_positions):
        elements_by_line_index.setdefault(line_index, []).append((element_start, element_index))
    element_ranges = []
    for highlight_range in highlight_ranges:
        line_elements = elements_by_line_index.get(highlight_range.line_index, [])
        starting_elements = [element for element in line_elements if element[0] <= highlight_range.start]
        if not starting_elements:
            continue
        element_start, element_index = starting_elements[-1]
        element_ranges.append(
            replace(
                highlight_range,
                line_index=element_index,
                start=highlight_range.start - element_start,
                end=highlight_range.end - element_start,
            )
        )
    return element_ranges


def find_cue_segment(classified_line: ClassifiedLine) -> ClassifiedSegment | None:
    """The character cue segment of the line, None when the line has no cue."""
    for segment in classified_line.segments:
        if segment.element_type == ScriptElementType.CHARACTER:
            return segment
    return None


def _find_free_slot_color(slot_colors: list[str], used_colors: set[str], reuse_index: int) -> str:
    """The first slot color not in `used_colors`; when all are used, cycle through the slots."""
    for slot_color in slot_colors:
        if slot_color not in used_colors:
            return slot_color
    return slot_colors[reuse_index % len(slot_colors)]


def _locate_names_in_cue(cue_text: str, names: list[str]) -> list[tuple[str, int, int]]:
    """(name, start, end) of each name in the cue text, as a whole word, case-insensitive.

    When one of the names is not written in the cue, the cue (without its outer spaces) is
    split into equal parts, one per name, so every selected speaker still shows.
    """
    name_matches = [(name, _find_whole_word(cue_text, name)) for name in names]
    if all(name_match is not None for _name, name_match in name_matches):
        return [(name, name_match.start(), name_match.end()) for name, name_match in name_matches]
    return _split_cue_evenly(cue_text, names)


def _find_whole_word(text: str, word: str) -> re.Match | None:
    """The first match of `word` in `text`, not inside a longer word ("AL" is not in "ALINE")."""
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.IGNORECASE)


def _split_cue_evenly(cue_text: str, names: list[str]) -> list[tuple[str, int, int]]:
    """One equal part of the trimmed cue per name, in the given order."""
    text_start = len(cue_text) - len(cue_text.lstrip())
    text_end = len(cue_text.rstrip())
    part_length = (text_end - text_start) / len(names)
    name_parts = []
    for name_index, name in enumerate(names):
        part_start = text_start + round(name_index * part_length)
        part_end = text_start + round((name_index + 1) * part_length)
        name_parts.append((name, part_start, part_end))
    return name_parts
