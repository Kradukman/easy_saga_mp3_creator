"""Convert an analyzed script to JSON and back, so a saved script is never analyzed again.

The lines keep all their formatting (layout clues and runs); the analysis keeps every
typed segment and who speaks each line. Values equal to their default are not written,
which keeps the episode files small and readable.
"""

from dataclasses import fields
from pathlib import Path

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.loaded_script import LoadedScript
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.script_line import ScriptLine, TextRun
from easy_saga.core.episode.script.text_format import format_runs_from_json, format_runs_to_json

_LINE_CLUE_FIELD_NAMES = tuple(
    line_field.name for line_field in fields(ScriptLine) if line_field.name not in ("text", "runs", "format_runs")
)
_RUN_FORMAT_FIELD_NAMES = tuple(
    run_field.name for run_field in fields(TextRun) if run_field.name not in ("start", "end")
)


class AnalyzedScriptJsonError(ValueError):
    """The saved script or analysis is malformed."""


def loaded_script_to_json(loaded_script: LoadedScript) -> dict:
    """The source of the script and all its lines with their formatting."""
    return {
        "source_path": str(loaded_script.source_path),
        "file_format": loaded_script.file_format,
        "lines": [_script_line_to_json(script_line) for script_line in loaded_script.lines],
    }


def loaded_script_from_json(json_script: dict) -> LoadedScript:
    """Rebuild the lines of a saved script.

    Raises:
        AnalyzedScriptJsonError: the saved script is malformed.
    """
    try:
        return LoadedScript(
            source_path=Path(json_script["source_path"]),
            file_format=str(json_script["file_format"]),
            lines=tuple(_script_line_from_json(json_line) for json_line in json_script["lines"]),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise AnalyzedScriptJsonError(f"Malformed script: {error}") from error


def analysis_to_json(analyzed_script: AnalyzedScript) -> dict:
    """The analysis of the lines (the lines themselves are saved once, by `loaded_script_to_json`)."""
    format_profile = analyzed_script.format_profile
    return {
        "format_profile": {
            "cue_style": format_profile.cue_style.value,
            "inline_separator": format_profile.inline_separator,
            "body_start_line_index": format_profile.body_start_line_index,
        },
        "classified_lines": [
            _classified_line_to_json(classified_line) for classified_line in analyzed_script.classified_lines
        ],
        "character_names": list(analyzed_script.character_names),
    }


def analysis_from_json(json_analysis: dict, loaded_script: LoadedScript) -> AnalyzedScript:
    """Rebuild a saved analysis of these lines.

    Raises:
        AnalyzedScriptJsonError: the analysis is malformed or does not match the lines.
    """
    try:
        json_profile = json_analysis["format_profile"]
        format_profile = ScriptFormatProfile(
            cue_style=CharacterCueStyle(json_profile["cue_style"]),
            inline_separator=str(json_profile.get("inline_separator", "")),
            body_start_line_index=int(json_profile.get("body_start_line_index", 0)),
        )
        classified_lines = tuple(
            _classified_line_from_json(line_index, json_line)
            for line_index, json_line in enumerate(json_analysis["classified_lines"])
        )
        character_names = tuple(str(name) for name in json_analysis.get("character_names", []))
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise AnalyzedScriptJsonError(f"Malformed analysis: {error}") from error
    if len(classified_lines) != len(loaded_script.lines):
        raise AnalyzedScriptJsonError("The analysis does not match the script lines")
    return AnalyzedScript(loaded_script, format_profile, classified_lines, character_names)


# ----- Lines ------------------------------------------------------------------


def _script_line_to_json(script_line: ScriptLine) -> dict:
    """Text, the layout clues that are set, and the runs."""
    json_line: dict = {"text": script_line.text}
    for field_name in _LINE_CLUE_FIELD_NAMES:
        clue_value = getattr(script_line, field_name)
        if clue_value:
            json_line[field_name] = clue_value
    if script_line.runs:
        json_line["runs"] = [_text_run_to_json(text_run) for text_run in script_line.runs]
    if script_line.format_runs:
        json_line["format_runs"] = format_runs_to_json(script_line.format_runs)
    return json_line


def _script_line_from_json(json_line: dict) -> ScriptLine:
    clue_values = {
        field_name: json_line[field_name] for field_name in _LINE_CLUE_FIELD_NAMES if field_name in json_line
    }
    runs = tuple(_text_run_from_json(json_run) for json_run in json_line.get("runs", []))
    format_runs = format_runs_from_json(json_line.get("format_runs", []))
    return ScriptLine(text=str(json_line["text"]), runs=runs, format_runs=format_runs, **clue_values)


def _text_run_to_json(text_run: TextRun) -> dict:
    json_run: dict = {"start": text_run.start, "end": text_run.end}
    for field_name in _RUN_FORMAT_FIELD_NAMES:
        format_value = getattr(text_run, field_name)
        if format_value:
            json_run[field_name] = format_value
    return json_run


def _text_run_from_json(json_run: dict) -> TextRun:
    format_values = {
        field_name: json_run[field_name] for field_name in _RUN_FORMAT_FIELD_NAMES if field_name in json_run
    }
    return TextRun(start=int(json_run["start"]), end=int(json_run["end"]), **format_values)


# ----- Analysis ---------------------------------------------------------------


def _classified_line_to_json(classified_line: ClassifiedLine) -> dict:
    """Segments as [start, end, type, rule, is_doubtful]; the line index is the position in the list."""
    json_line: dict = {
        "segments": [
            [segment.start, segment.end, segment.element_type.value, segment.rule_name, segment.is_doubtful]
            for segment in classified_line.segments
        ]
    }
    if classified_line.speaker_name:
        json_line["speaker_name"] = classified_line.speaker_name
    if classified_line.speaker_names:
        json_line["speaker_names"] = list(classified_line.speaker_names)
    return json_line


def _classified_line_from_json(line_index: int, json_line: dict) -> ClassifiedLine:
    segments = tuple(
        ClassifiedSegment(int(start), int(end), ScriptElementType(type_value), str(rule_name), bool(is_doubtful))
        for start, end, type_value, rule_name, is_doubtful in json_line["segments"]
    )
    return ClassifiedLine(
        line_index=line_index,
        segments=segments,
        speaker_name=str(json_line.get("speaker_name", "")),
        speaker_names=tuple(str(name) for name in json_line.get("speaker_names", [])),
    )
