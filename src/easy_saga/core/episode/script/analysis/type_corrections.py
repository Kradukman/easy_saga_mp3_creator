"""User corrections of segment types ("this indication is really a sound design").

Corrections are kept apart from the automatic analysis and applied on top of it,
so they can be undone, reset, saved and reapplied when the script is opened again.
Each correction stores the text of its line: if the script file changed since,
the correction is dropped instead of landing on the wrong text.
"""

from dataclasses import dataclass, replace

from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine

USER_CORRECTION_RULE_NAME = "user_correction"
# Opening bracket -> closing bracket, included when the user selects only the inside.
_ENCLOSING_BRACKETS = {"(": ")", "[": "]", "{": "}"}


@dataclass(frozen=True)
class TypeCorrection:
    """The user's choice of type for a part of a line.

    Attributes:
        line_index: Line of the script.
        start: Index of the first corrected character in the line text.
        end: Index just after the last corrected character.
        element_type: Type chosen by the user.
        line_text: Text of the whole line when the correction was made.
    """

    line_index: int
    start: int
    end: int
    element_type: ScriptElementType
    line_text: str


def snap_range_to_text(line_text: str, start: int, end: int) -> tuple[int, int] | None:
    """Adjust a selected range: trim spaces, include brackets around a selected inside.

    Returns None when the range holds no visible text.
    """
    selected_text = line_text[start:end]
    if not selected_text.strip():
        return None
    start += len(selected_text) - len(selected_text.lstrip())
    end -= len(selected_text) - len(selected_text.rstrip())
    is_inside_brackets = (
        start > 0 and end < len(line_text) and _ENCLOSING_BRACKETS.get(line_text[start - 1]) == line_text[end]
    )
    if is_inside_brackets:
        return start - 1, end + 1
    return start, end


def apply_type_corrections(analyzed_script: AnalyzedScript, corrections: list[TypeCorrection]) -> AnalyzedScript:
    """Return a copy of the analysis where the corrected ranges have the user's types.

    Later corrections win over earlier ones; the automatic analysis is not modified.
    """
    if not corrections:
        return analyzed_script
    corrections_by_line_index: dict[int, list[TypeCorrection]] = {}
    for correction in corrections:
        corrections_by_line_index.setdefault(correction.line_index, []).append(correction)
    corrected_lines = tuple(
        _apply_line_corrections(classified_line, corrections_by_line_index.get(classified_line.line_index, []))
        for classified_line in analyzed_script.classified_lines
    )
    return replace(analyzed_script, classified_lines=corrected_lines)


def remove_corrections_overlapping(
    corrections: list[TypeCorrection], line_index: int, start: int, end: int
) -> list[TypeCorrection]:
    """Return the corrections without those touching this range (back to the automatic type)."""
    return [
        correction
        for correction in corrections
        if not (correction.line_index == line_index and correction.start < end and start < correction.end)
    ]


def type_corrections_to_json(corrections: list[TypeCorrection]) -> list[dict]:
    """Convert corrections to JSON-ready dictionaries."""
    return [
        {
            "line_index": correction.line_index,
            "start": correction.start,
            "end": correction.end,
            "element_type": correction.element_type.value,
            "line_text": correction.line_text,
        }
        for correction in corrections
    ]


def type_corrections_from_json(json_corrections: list[dict], lines: tuple[ScriptLine, ...]) -> list[TypeCorrection]:
    """Rebuild saved corrections, dropping those whose line changed or which are malformed."""
    corrections = []
    for json_correction in json_corrections:
        try:
            correction = TypeCorrection(
                line_index=int(json_correction["line_index"]),
                start=int(json_correction["start"]),
                end=int(json_correction["end"]),
                element_type=ScriptElementType(json_correction["element_type"]),
                line_text=str(json_correction["line_text"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        is_line_unchanged = (
            0 <= correction.line_index < len(lines) and lines[correction.line_index].text == correction.line_text
        )
        if is_line_unchanged:
            corrections.append(correction)
    return corrections


def _apply_line_corrections(classified_line: ClassifiedLine, line_corrections: list[TypeCorrection]) -> ClassifiedLine:
    """Overlay the corrections of one line on its segments."""
    if not line_corrections:
        return classified_line
    segments = list(classified_line.segments)
    for correction in line_corrections:
        segments = _cut_out_range(segments, correction.start, correction.end)
        segments.append(
            ClassifiedSegment(correction.start, correction.end, correction.element_type, USER_CORRECTION_RULE_NAME)
        )
    segments.sort(key=lambda segment: segment.start)
    return replace(classified_line, segments=tuple(segments))


def _cut_out_range(segments: list[ClassifiedSegment], start: int, end: int) -> list[ClassifiedSegment]:
    """Remove [start, end) from the segments, keeping the parts before and after it."""
    remaining_segments = []
    for segment in segments:
        if segment.end <= start or segment.start >= end:
            remaining_segments.append(segment)
            continue
        if segment.start < start:
            remaining_segments.append(replace(segment, end=start))
        if segment.end > end:
            remaining_segments.append(replace(segment, start=end))
    return remaining_segments
