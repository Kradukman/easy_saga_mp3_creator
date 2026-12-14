"""Script elements on the clipboard, so a copy keeps each line's type from one script to another.

The editor puts the copied lines in the clipboard twice: as plain text (for other apps) and as
JSON under `ELEMENTS_MIME_TYPE` (types, typed words of dialogs, source formatting, layout).
"""

import json
from dataclasses import asdict, replace

from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import TextRun, clip_text_runs
from easy_saga.core.episode.script.text_format import clip_format_runs, format_runs_from_json, format_runs_to_json

ELEMENTS_MIME_TYPE = "application/x-easy-saga-script-elements"


def write_elements_json(script_elements: list[ScriptElement]) -> str:
    """The elements as JSON (types written by their value, e.g. "dialog")."""
    return json.dumps([_element_to_dict(script_element) for script_element in script_elements], ensure_ascii=False)


def read_elements_json(elements_json: str) -> list[ScriptElement]:
    """Elements written by `write_elements_json`; [] if the text is not that (pasted as plain text then)."""
    try:
        return [_element_from_dict(element_dict) for element_dict in json.loads(elements_json)]
    except (ValueError, TypeError, KeyError, AttributeError):
        return []


def clip_element(script_element: ScriptElement, start: int, end: int) -> ScriptElement:
    """The part text[start:end] of a line, with its typed words and formatting moved to the new positions."""
    clipped_segments = []
    for inline_segment in script_element.inline_segments:
        clipped_start, clipped_end = max(inline_segment.start, start), min(inline_segment.end, end)
        if clipped_start < clipped_end:
            clipped_segments.append(
                InlineSegment(clipped_start - start, clipped_end - start, inline_segment.element_type)
            )
    return replace(
        script_element,
        text=script_element.text[start:end],
        inline_segments=tuple(clipped_segments),
        runs=clip_text_runs(script_element.runs, start, end),
        format_runs=clip_format_runs(script_element.format_runs, start, end),
    )


def _element_to_dict(script_element: ScriptElement) -> dict:
    return {
        "type": script_element.element_type.value,
        "text": script_element.text,
        "is_in_speech": script_element.is_in_speech,
        "inline_segments": [
            {"start": segment.start, "end": segment.end, "type": segment.element_type.value}
            for segment in script_element.inline_segments
        ],
        "runs": [asdict(text_run) for text_run in script_element.runs],
        "format_runs": format_runs_to_json(script_element.format_runs),
        "is_centered": script_element.is_centered,
        "is_indented": script_element.is_indented,
    }


def _element_from_dict(element_dict: dict) -> ScriptElement:
    return ScriptElement(
        ScriptElementType(element_dict["type"]),
        str(element_dict["text"]),
        bool(element_dict.get("is_in_speech", False)),
        tuple(
            InlineSegment(int(segment["start"]), int(segment["end"]), ScriptElementType(segment["type"]))
            for segment in element_dict.get("inline_segments", [])
        ),
        runs=tuple(TextRun(**run_dict) for run_dict in element_dict.get("runs", [])),
        format_runs=format_runs_from_json(element_dict.get("format_runs", [])),
        is_centered=bool(element_dict.get("is_centered", False)),
        is_indented=bool(element_dict.get("is_indented", False)),
    )
