"""Write script elements as Fountain (https://fountain.io), the open plain-text screenplay format.

Every element type is written explicitly, so reading the file back gives the same types:
    .HEADING            scene heading (forced)
    @Name               character (forced: keeps the name's case)
    text                dialog, under its character
    (text)              direction inside a speech (SFX: / MUSIC: inside for sound / music)
    !text               indication between speeches (forced action)
    !SFX: text          sound design
    !MUSIC: text        music
    [[text]]            note
Bold, italic and underlined words (runs) are written *italic*, **bold**, _underline_;
a real "*" or "_" is escaped ("\\*"). Fonts and sizes have no Fountain syntax: they are not written.
"""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.script.analysis.direction_classification import classify_direction_text
from easy_saga.core.episode.script.line_types import get_line_type
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.script_line import TextRun

# Emphasis markers, outermost first (closed in reverse order), and the escape of a real marker character.
_EMPHASIS_MARKERS = (("is_underlined", "_"), ("is_bold", "**"), ("is_italic", "*"))
_ESCAPED_CHARACTERS = ("\\", "*", "_")


def write_fountain_text(script_elements: list[ScriptElement]) -> str:
    """The Fountain text of these elements, ending with a line break."""
    fountain_lines: list[str] = []
    for script_element in script_elements:
        if starts_new_paragraph(script_element) and fountain_lines:
            fountain_lines.append("")
        fountain_lines.append(_write_element(_with_emphasis_markers(script_element)))
    return "\n".join(fountain_lines) + "\n"


def save_fountain_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a UTF-8 .fountain file.

    Raises:
        OSError: The file cannot be written.
    """
    write_text_atomically(path, write_fountain_text(script_elements))


def starts_new_paragraph(script_element: ScriptElement) -> bool:
    """Directions between speeches, headings, characters and notes are separate Fountain paragraphs."""
    line_type = get_line_type(script_element.element_type)
    return line_type.starts_fountain_paragraph or (line_type.is_direction and not script_element.is_in_speech)


def _with_emphasis_markers(script_element: ScriptElement) -> ScriptElement:
    """The element text with its runs written as emphasis markers (inline segments moved to match)."""
    element_text = script_element.text
    has_marker_character = any(character in element_text for character in _ESCAPED_CHARACTERS)
    emphasized_runs = [
        text_run for text_run in script_element.runs if any(getattr(text_run, flag) for flag, _ in _EMPHASIS_MARKERS)
    ]
    if not emphasized_runs and not has_marker_character:
        return script_element
    insertions = _list_marker_insertions(element_text, emphasized_runs)
    written_parts = []
    new_offsets = []
    for character_index, character in enumerate(element_text):
        written_parts.append(insertions.get(character_index, ""))
        new_offsets.append(len("".join(written_parts)))
        written_parts.append("\\" + character if character in _ESCAPED_CHARACTERS else character)
    written_parts.append(insertions.get(len(element_text), ""))
    new_offsets.append(len("".join(written_parts)))
    inline_segments = tuple(
        replace(inline_segment, start=new_offsets[inline_segment.start], end=new_offsets[inline_segment.end])
        for inline_segment in script_element.inline_segments
    )
    return replace(script_element, text="".join(written_parts), inline_segments=inline_segments, runs=())


def _list_marker_insertions(element_text: str, emphasized_runs: list[TextRun]) -> dict[int, str]:
    """Text offset -> markers to write there; runs are trimmed of spaces (Fountain needs text next to a marker)."""
    insertions: dict[int, str] = {}
    for text_run in emphasized_runs:
        run_text = element_text[text_run.start : text_run.end]
        if not run_text.strip():
            continue
        run_start = text_run.start + len(run_text) - len(run_text.lstrip())
        run_end = text_run.end - (len(run_text) - len(run_text.rstrip()))
        markers = [marker for flag, marker in _EMPHASIS_MARKERS if getattr(text_run, flag)]
        insertions[run_start] = insertions.get(run_start, "") + "".join(markers)
        insertions[run_end] = "".join(reversed(markers)) + insertions.get(run_end, "")
    return insertions


def _write_element(script_element: ScriptElement) -> str:
    """A line in Fountain: its type's prefix ("." heading, "@" character), a note in [[ ]], a direction forced."""
    line_type = get_line_type(script_element.element_type)
    text = script_element.text.strip()
    if line_type.is_note:
        return f"[[{text}]]"
    if line_type.is_direction:
        direction_text = line_type.fountain_prefix + text
        return f"({direction_text})" if script_element.is_in_speech else "!" + direction_text
    if line_type.holds_inline_directions:
        return _write_dialog_text(script_element)
    return line_type.fountain_prefix + text


def _write_dialog_text(script_element: ScriptElement) -> str:
    """The dialog with its inline parts made explicit: "(whispering)", "(SFX: a door)"."""
    dialog_text = script_element.text
    written_parts = []
    written_until = 0
    for inline_segment in script_element.inline_segments:
        written_parts.append(dialog_text[written_until : inline_segment.start])
        written_parts.append(_write_inline_segment(dialog_text, inline_segment))
        written_until = inline_segment.end
    written_parts.append(dialog_text[written_until:])
    return "".join(written_parts).strip()


def _write_inline_segment(dialog_text: str, inline_segment: InlineSegment) -> str:
    """Keep the writer's text when reading it back gives the same type; otherwise add brackets and a prefix."""
    segment_text = dialog_text[inline_segment.start : inline_segment.end]
    is_enclosed = segment_text[:1] in "([" and segment_text[-1:] in ")]"
    read_back_type, _is_doubtful = classify_direction_text(segment_text, is_standalone=False)
    if is_enclosed and read_back_type == inline_segment.element_type:
        return segment_text
    inner_text = segment_text.strip("()[] ")
    return f"({get_line_type(inline_segment.element_type).fountain_prefix}{inner_text})"
