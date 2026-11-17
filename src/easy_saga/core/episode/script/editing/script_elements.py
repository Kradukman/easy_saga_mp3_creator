"""A script as a list of typed elements: the model of the script editor.

One element per line, with its type known (written by the user), unlike an imported
file whose types are guessed. Two conversions:
- `build_script_elements`: an analyzed script (any format, corrections applied) -> elements to edit;
- `analyze_script_elements`: edited elements -> an AnalyzedScript for every view, without guessing.
"""

from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle, normalize_character_name
from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.loaded_script import LoadedScript
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.script_line import ScriptLine, TextRun, clip_text_runs
from easy_saga.core.episode.script.text_format import FormatRun, clip_format_runs

EDITOR_RULE_NAME = "editor"
# The kinds of direction: they can be inside a speech or between speeches.
DIRECTION_TYPES = (ScriptElementType.INDICATION, ScriptElementType.SOUND_DESIGN, ScriptElementType.MUSIC)
_ENCLOSING_CHARACTERS = "()[]{} \t"
# Types an imported line may have that the editor shows as another type.
_EDITOR_TYPE_BY_IMPORTED_TYPE = {
    ScriptElementType.FRONT_MATTER: ScriptElementType.NOTE,
    ScriptElementType.OTHER: ScriptElementType.INDICATION,
}


@dataclass(frozen=True)
class InlineSegment:
    """A part of a dialog with another type, e.g. "(whispering)" (offsets in the dialog text)."""

    start: int
    end: int
    element_type: ScriptElementType


@dataclass(frozen=True)
class ScriptElement:
    """One line of an edited script.

    Attributes:
        element_type: What the line is.
        text: The text as typed (capitals of the layout are display only).
        is_in_speech: For a direction: it belongs to the current speech ("(sighs)" between
            two dialog lines of one character), so it is laid out with the dialog.
        inline_segments: Typed parts of a dialog line, in order.
        runs: Formatting of parts of the text, as in the source file (offsets in `text`).
        format_runs: The user's formatting of parts of the text (offsets in `text`).
        is_centered, is_indented: Paragraph layout of the source file line.
    """

    element_type: ScriptElementType
    text: str
    is_in_speech: bool = False
    inline_segments: tuple[InlineSegment, ...] = ()
    runs: tuple[TextRun, ...] = ()
    format_runs: tuple[FormatRun, ...] = ()
    is_centered: bool = False
    is_indented: bool = False


def build_script_elements(analyzed_script: AnalyzedScript) -> list[ScriptElement]:
    """The elements of an analyzed script (blank lines are dropped: the layout spaces the elements)."""
    return [script_element for script_element, _line_index, _start in _build_positioned_elements(analyzed_script)]


def list_element_source_positions(analyzed_script: AnalyzedScript) -> list[tuple[int, int]]:
    """For each element of `build_script_elements`, the line it comes from and where its text starts there."""
    return [(line_index, start) for _script_element, line_index, start in _build_positioned_elements(analyzed_script)]


def analyze_script_elements(script_elements: list[ScriptElement], source_path: Path) -> AnalyzedScript:
    """An AnalyzedScript built from typed elements: the types are the user's, nothing is guessed."""
    loaded_script = LoadedScript(
        source_path=source_path,
        file_format=source_path.suffix.lstrip(".").lower(),
        lines=tuple(_build_script_line(script_element) for script_element in script_elements),
    )
    classified_lines = []
    display_names_by_key: dict[str, str] = {}
    speaker_name = ""
    for line_index, script_element in enumerate(script_elements):
        speaker_name = _update_speaker(script_element, speaker_name)
        if script_element.element_type == ScriptElementType.CHARACTER and speaker_name:
            display_names_by_key.setdefault(normalize_character_name(speaker_name), speaker_name)
        line_speaker_name = speaker_name if _is_spoken(script_element) else ""
        line_speaker_name = display_names_by_key.get(normalize_character_name(line_speaker_name), line_speaker_name)
        classified_lines.append(
            ClassifiedLine(
                line_index=line_index,
                segments=_build_element_segments(script_element),
                speaker_name=line_speaker_name,
                speaker_names=(line_speaker_name,) if line_speaker_name else (),
            )
        )
    return AnalyzedScript(
        loaded_script=loaded_script,
        format_profile=ScriptFormatProfile(cue_style=CharacterCueStyle.NATIVE),
        classified_lines=tuple(classified_lines),
        character_names=tuple(sorted(display_names_by_key.values(), key=str.casefold)),
    )


# ----- From an analyzed script -------------------------------------------------


def _build_line_elements(classified_line: ClassifiedLine, line_text: str) -> list[ScriptElement]:
    """One line -> its elements: a cue line "NELI, essoufflée -- Oh non" gives Character, (essoufflée), Dialog."""
    segments = classified_line.segments
    character_segments = [segment for segment in segments if segment.element_type == ScriptElementType.CHARACTER]
    if character_segments:
        return _build_cue_line_elements(segments, line_text)
    if any(segment.element_type == ScriptElementType.DIALOG for segment in segments):
        return [_build_dialog_element(segments, line_text)]
    return [_build_whole_line_element(segments[0], line_text, is_in_speech=bool(classified_line.speaker_name))]


def _build_positioned_elements(analyzed_script: AnalyzedScript) -> list[tuple[ScriptElement, int, int]]:
    """(element, source line index, start of its text in that line) for every element of the script."""
    script_lines = analyzed_script.loaded_script.lines
    positioned_elements = []
    for classified_line in analyzed_script.classified_lines:
        if classified_line.segments:
            script_line = script_lines[classified_line.line_index]
            line_elements = _build_line_elements(classified_line, script_line.text)
            positioned_elements += _position_line_elements(line_elements, script_line, classified_line.line_index)
    return positioned_elements


def _position_line_elements(
    line_elements: list[ScriptElement], script_line: ScriptLine, line_index: int
) -> list[tuple[ScriptElement, int, int]]:
    """Find each element's text in its line; give it the line layout and its share of the runs."""
    positioned_elements = []
    search_start = 0
    for script_element in line_elements:
        formatted_element = replace(script_element, is_centered=script_line.is_centered, is_indented=script_line.is_indented)
        element_start = script_line.text.find(script_element.text, search_start)
        if element_start < 0:
            positioned_elements.append((formatted_element, line_index, search_start))
            continue
        element_end = element_start + len(script_element.text)
        if script_line.runs:
            formatted_element = replace(formatted_element, runs=clip_text_runs(script_line.runs, element_start, element_end))
        if script_line.format_runs:
            clipped_format_runs = clip_format_runs(script_line.format_runs, element_start, element_end)
            formatted_element = replace(formatted_element, format_runs=clipped_format_runs)
        positioned_elements.append((formatted_element, line_index, element_start))
        search_start = element_end
    return positioned_elements


def _build_cue_line_elements(segments: tuple[ClassifiedSegment, ...], line_text: str) -> list[ScriptElement]:
    """Character name, its qualifiers as speech directions, then the inline dialog if any."""
    script_elements = []
    first_dialog_index = next(
        (index for index, segment in enumerate(segments) if segment.element_type == ScriptElementType.DIALOG),
        len(segments),
    )
    for segment in segments[:first_dialog_index]:
        if segment.element_type == ScriptElementType.CHARACTER:
            script_elements.append(ScriptElement(ScriptElementType.CHARACTER, line_text[segment.start : segment.end]))
        else:
            script_elements.append(_build_whole_line_element(segment, line_text, is_in_speech=True))
    dialog_segments = segments[first_dialog_index:]
    if dialog_segments:
        script_elements.append(_build_dialog_element(dialog_segments, line_text))
    return script_elements


def _build_dialog_element(segments: tuple[ClassifiedSegment, ...], line_text: str) -> ScriptElement:
    """The dialog text of these segments, its other-typed parts kept as inline segments."""
    dialog_start, dialog_end = segments[0].start, segments[-1].end
    inline_segments = tuple(
        InlineSegment(segment.start - dialog_start, segment.end - dialog_start, segment.element_type)
        for segment in segments
        if segment.element_type != ScriptElementType.DIALOG
    )
    return ScriptElement(ScriptElementType.DIALOG, line_text[dialog_start:dialog_end], inline_segments=inline_segments)


def _build_whole_line_element(segment: ClassifiedSegment, line_text: str, is_in_speech: bool) -> ScriptElement:
    """A heading, note or direction; directions lose their brackets (the layout shows the type)."""
    element_type = _EDITOR_TYPE_BY_IMPORTED_TYPE.get(segment.element_type, segment.element_type)
    element_text = line_text[segment.start : segment.end].strip()
    if element_type in DIRECTION_TYPES:
        return ScriptElement(element_type, element_text.strip(_ENCLOSING_CHARACTERS), is_in_speech=is_in_speech)
    return ScriptElement(element_type, element_text)


# ----- To an analyzed script ---------------------------------------------------


def _build_script_line(script_element: ScriptElement) -> ScriptLine:
    """The line of an element, with the formatting it came with (or was given in the editor)."""
    return ScriptLine(
        text=script_element.text,
        is_centered=script_element.is_centered,
        is_indented=script_element.is_indented,
        runs=script_element.runs,
        format_runs=script_element.format_runs,
    )


def _update_speaker(script_element: ScriptElement, speaker_name: str) -> str:
    """A character line starts a speech; a heading or a direction between speeches ends it."""
    if script_element.element_type == ScriptElementType.CHARACTER:
        return script_element.text.strip()
    if script_element.element_type == ScriptElementType.DIALOG or script_element.is_in_speech:
        return speaker_name
    return ""


def _is_spoken(script_element: ScriptElement) -> bool:
    return script_element.element_type in (ScriptElementType.CHARACTER, ScriptElementType.DIALOG) or (
        script_element.is_in_speech
    )


def _build_element_segments(script_element: ScriptElement) -> tuple[ClassifiedSegment, ...]:
    """Whole-line segment, or for a dialog: its inline segments and the dialog parts between them."""
    if not script_element.text.strip():
        return ()
    if script_element.element_type != ScriptElementType.DIALOG or not script_element.inline_segments:
        return (ClassifiedSegment(0, len(script_element.text), script_element.element_type, EDITOR_RULE_NAME),)
    segments = []
    dialog_start = 0
    for inline_segment in script_element.inline_segments:
        segments += _dialog_segment_if_not_blank(script_element.text, dialog_start, inline_segment.start)
        segments.append(
            ClassifiedSegment(inline_segment.start, inline_segment.end, inline_segment.element_type, EDITOR_RULE_NAME)
        )
        dialog_start = inline_segment.end
    segments += _dialog_segment_if_not_blank(script_element.text, dialog_start, len(script_element.text))
    return tuple(segments)


def _dialog_segment_if_not_blank(text: str, start: int, end: int) -> list[ClassifiedSegment]:
    if not text[start:end].strip():
        return []
    return [ClassifiedSegment(start, end, ScriptElementType.DIALOG, EDITOR_RULE_NAME)]
