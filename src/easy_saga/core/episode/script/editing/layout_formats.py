"""Turn the formatting the user made in an episode into a page layout ("Save layout").

The formats of a line type, as the lines show them: the type's format (the layout's, with the
episode's changes), and the whole lines formatted on their own ("this line only", drawn over the
type's format). A layout keeps one format per line type, one per character and one per setup;
when a type has several, the user chooses.
"""

from dataclasses import dataclass, replace

from easy_saga.core.episode.script.editing.page_layouts import LAID_OUT_TYPES, ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat


@dataclass(frozen=True)
class LineTypeFormat:
    """One format found for a line type.

    Attributes:
        text_format: The format, as the lines show it.
        example_text: A line that has it ("" for the format of the whole type).
        line_count: How many lines have it on their own (0 for the format of the whole type).
    """

    text_format: TextFormat
    example_text: str
    line_count: int


def list_line_type_formats(
    script_elements: list[ScriptElement], shown_type_formats: dict[ScriptElementType, TextFormat]
) -> dict[ScriptElementType, list[LineTypeFormat]]:
    """The distinct formats of each line type: the type's format first, then the whole lines' own ones.

    Args:
        shown_type_formats: The text format of each type as drawn (the layout's with the episode's changes).

    A format run covering only some letters of a line is not a format of its type.
    """
    formats_by_type: dict[ScriptElementType, list[LineTypeFormat]] = {}
    for element_type, type_format in shown_type_formats.items():
        formats_by_type[element_type] = [LineTypeFormat(type_format, "", 0)]
    for script_element in script_elements:
        whole_line_format = get_shown_line_format(script_element, shown_type_formats)
        if whole_line_format is None or script_element.element_type not in LAID_OUT_TYPES:
            continue
        type_formats_found = formats_by_type.setdefault(script_element.element_type, [])
        known_index = next(
            (index for index, found in enumerate(type_formats_found) if found.text_format == whole_line_format), None
        )
        if known_index is None:
            type_formats_found.append(LineTypeFormat(whole_line_format, script_element.text, 1))
        else:
            found = type_formats_found[known_index]
            example_text = found.example_text or script_element.text
            type_formats_found[known_index] = replace(found, example_text=example_text, line_count=found.line_count + 1)
    return formats_by_type


def get_whole_line_format(script_element: ScriptElement) -> TextFormat | None:
    """The format of a line formatted as a whole (one run over all its text, spaces around aside), else None."""
    text_start = len(script_element.text) - len(script_element.text.lstrip())
    text_end = len(script_element.text.rstrip())
    if text_start >= text_end or len(script_element.format_runs) != 1:
        return None
    format_run = script_element.format_runs[0]
    return format_run.text_format if format_run.start <= text_start and format_run.end >= text_end else None


def get_shown_line_format(
    script_element: ScriptElement, shown_type_formats: dict[ScriptElementType, TextFormat]
) -> TextFormat | None:
    """How a line formatted as a whole looks (its own format over its type's).

    None for a line not formatted as a whole.
    """
    whole_line_format = get_whole_line_format(script_element)
    if whole_line_format is None:
        return None
    return shown_type_formats.get(script_element.element_type, TextFormat()).merged_with(whole_line_format)


def build_layout_with_formatting(
    layout: ScriptPageLayout,
    chosen_type_formats: dict[ScriptElementType, TextFormat],
    character_formats: dict[str, TextFormat],
    setup_formats: dict[str, TextFormat],
) -> ScriptPageLayout:
    """The layout with these formats: each chosen type format replaces the type's; characters' and setups' are added."""
    return replace(
        layout,
        text_formats={**layout.text_formats, **chosen_type_formats},
        character_formats=_merge_formats(layout.character_formats, character_formats),
        setup_formats=_merge_formats(layout.setup_formats, setup_formats),
    )


def without_whole_line_formats(
    script_elements: list[ScriptElement],
    element_type: ScriptElementType,
    shown_type_formats: dict[ScriptElementType, TextFormat],
    only_format: TextFormat | None = None,
) -> dict[int, tuple[FormatRun, ...]]:
    """Element index -> format runs left, for the lines of this type formatted as a whole that lose their format.

    Args:
        shown_type_formats: The type formats as drawn before the save (the lines' formats are compared as shown).
        only_format: Remove only the lines showing this format (it became the layout's: redundant on them),
            else every whole-line format.
    """
    format_runs_by_index = {}
    for element_index, script_element in enumerate(script_elements):
        shown_line_format = get_shown_line_format(script_element, shown_type_formats)
        if script_element.element_type != element_type or shown_line_format is None:
            continue
        if only_format is None or shown_line_format == only_format:
            format_runs_by_index[element_index] = ()
    return format_runs_by_index


def _merge_formats(base_formats: dict, added_formats: dict) -> dict:
    merged_formats = dict(base_formats)
    for key, added_format in added_formats.items():
        merged_formats[key] = merged_formats.get(key, TextFormat()).merged_with(added_format)
    return merged_formats
