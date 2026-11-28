"""Reader for Fountain scripts (.fountain), keeping the element type of each line.

Fountain marks its elements in plain text (https://fountain.io/syntax), so the types
are read, not guessed, and stored in `source_element_type` like Final Draft types:
- scene headings: "INT. ..." / "EXT. ..." or forced ".HEADING"; sections "# Act" too;
- characters: a line in capitals (or forced "@Name") after a blank line, with text under it;
- under a character: "(parentheticals)" and dialog, until a blank line;
- notes "[[...]]", synopses "= ...", the title page "Key: value" at the top;
- "!text" forced action; "SFX: ..." / "MUSIC: ..." / "AMB: ..." lines (this app's convention) for sound, music and a
  place's ambience;
- anything else is action, typed later from its keywords.
Emphasis is kept as runs and removed from the text: *italic*, **bold**, ***bold italic***,
_underline_ ("\\*" is a real star).
"""

import re
from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.loading.readers.plain_text_reader import read_plain_text_file
from easy_saga.core.episode.script.script_line import ScriptLine, TextRun, locate_text_runs

SCENE_HEADING_TYPE = "Scene Heading"
CHARACTER_TYPE = "Character"
DIALOGUE_TYPE = "Dialogue"
PARENTHETICAL_TYPE = "Parenthetical"
ACTION_TYPE = "Action"
INDICATION_TYPE = "Indication"
SOUND_DESIGN_TYPE = "Sound Design"
MUSIC_TYPE = "Music"
PLACE_TYPE = "Place"
_TYPES_BY_PREFIX = {"sfx": SOUND_DESIGN_TYPE, "music": MUSIC_TYPE, "amb": PLACE_TYPE}
NOTE_TYPE = "Note"

_SCENE_HEADING_PATTERN = re.compile(r"^(int|ext|est|int\.?/ext|i/e)[. ]", re.IGNORECASE)
_TITLE_PAGE_KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z ]*:")
_DIRECTION_PREFIX_PATTERN = re.compile(r"^(sfx|music|amb)\s*:\s*", re.IGNORECASE)
_NOTE_PATTERN = re.compile(r"^\[\[(.*)\]\]$")
# Emphasis markers, longest first, with the formatting they switch on and off.
_EMPHASIS_MARKERS = {
    "***": ("is_bold", "is_italic"),
    "**": ("is_bold",),
    "*": ("is_italic",),
    "_": ("is_underlined",),
}
_ESCAPE_CHARACTER = "\\"


def read_fountain_file(path: Path) -> list[ScriptLine]:
    """Return the lines of a Fountain file, each with its Fountain element type ("" for blank lines)."""
    raw_lines = [script_line.text for script_line in read_plain_text_file(path)]
    script_lines = []
    line_index = _read_title_page(raw_lines, script_lines)
    is_in_speech = False
    while line_index < len(raw_lines):
        raw_line = raw_lines[line_index].rstrip()
        if not raw_line.strip():
            script_lines.append(ScriptLine(text=""))
            is_in_speech = False
        elif is_in_speech:
            script_lines.append(_read_speech_line(raw_line.strip()))
        elif _is_character_line(raw_lines, line_index):
            script_lines.append(
                ScriptLine(text=raw_line.strip().lstrip("@").rstrip("^ "), source_element_type=CHARACTER_TYPE)
            )
            is_in_speech = True
        else:
            script_lines.append(_read_paragraph_line(raw_line.strip()))
        line_index += 1
    return [_read_emphasis(script_line) for script_line in script_lines]


def _read_emphasis(script_line: ScriptLine) -> ScriptLine:
    """The line without its emphasis markers, the emphasized parts kept as runs."""
    if not any(marker in script_line.text for marker in (*_EMPHASIS_MARKERS, _ESCAPE_CHARACTER)):
        return script_line
    formatted_pieces = _split_emphasis(script_line.text)
    plain_text = "".join(piece_text for piece_text, _piece_format in formatted_pieces)
    return replace(script_line, text=plain_text, runs=locate_text_runs(plain_text, formatted_pieces))


def _split_emphasis(text: str) -> list[tuple[str, TextRun]]:
    """Cut the text at its markers: one (text, format) piece per character, markers dropped.

    As in Fountain, a marker opens an emphasis only when text follows it without a space
    and the same marker closes it later, right after text: a lone star ("5 * 3") stays.
    """
    current_format = TextRun(start=0, end=0)
    formatted_pieces = []
    character_index = 0
    while character_index < len(text):
        if text[character_index] == _ESCAPE_CHARACTER and character_index + 1 < len(text):
            formatted_pieces.append((text[character_index + 1], current_format))
            character_index += 2
            continue
        marker = _find_emphasis_marker(text, character_index, current_format)
        if marker:
            current_format = _toggle_emphasis(current_format, marker)
            character_index += len(marker)
            continue
        formatted_pieces.append((text[character_index], current_format))
        character_index += 1
    return formatted_pieces


def _find_emphasis_marker(text: str, character_index: int, current_format: TextRun) -> str:
    """The marker starting here that opens (closed later) or closes an emphasis, else ""."""
    for marker, format_flags in _EMPHASIS_MARKERS.items():
        if not text.startswith(marker, character_index):
            continue
        is_closing = all(getattr(current_format, format_flag) for format_flag in format_flags)
        if is_closing or _is_opening_marker(text, character_index, marker):
            return marker
    return ""


def _is_opening_marker(text: str, marker_index: int, marker: str) -> bool:
    """True if text follows the marker without a space and an unescaped marker closes it later."""
    text_start = marker_index + len(marker)
    if text_start >= len(text) or text[text_start].isspace():
        return False
    closing_index = text.find(marker, text_start + 1)
    while closing_index >= 0:
        is_after_text = not text[closing_index - 1].isspace() and text[closing_index - 1] != _ESCAPE_CHARACTER
        if is_after_text:
            return True
        closing_index = text.find(marker, closing_index + 1)
    return False


def _toggle_emphasis(current_format: TextRun, marker: str) -> TextRun:
    """Switch the formatting of this marker on or off."""
    format_flags = _EMPHASIS_MARKERS[marker]
    is_closing = all(getattr(current_format, format_flag) for format_flag in format_flags)
    return replace(current_format, **{format_flag: not is_closing for format_flag in format_flags})


def _read_title_page(raw_lines: list[str], script_lines: list[ScriptLine]) -> int:
    """The "Title: ..." block at the top, kept as notes; return the index of the first line after it."""
    if not raw_lines or not _TITLE_PAGE_KEY_PATTERN.match(raw_lines[0]):
        return 0
    line_index = 0
    while line_index < len(raw_lines) and raw_lines[line_index].strip():
        script_lines.append(ScriptLine(text=raw_lines[line_index].strip(), source_element_type=NOTE_TYPE))
        line_index += 1
    return line_index


def _is_character_line(raw_lines: list[str], line_index: int) -> bool:
    """ "@Name", or a line in capitals after a blank line and followed by text."""
    line_text = raw_lines[line_index].strip()
    if line_text.startswith("@"):
        return True
    is_after_blank = line_index == 0 or not raw_lines[line_index - 1].strip()
    has_text_after = line_index + 1 < len(raw_lines) and bool(raw_lines[line_index + 1].strip())
    name_part = line_text.split("(")[0].rstrip("^ ")
    is_in_capitals = name_part.isupper() and not _SCENE_HEADING_PATTERN.match(line_text)
    return is_after_blank and has_text_after and is_in_capitals and not line_text.startswith(("!", "."))


def _read_speech_line(line_text: str) -> ScriptLine:
    """Under a character: a "(direction)" (maybe "(SFX: ...)") or dialog."""
    if line_text.startswith("(") and line_text.endswith(")"):
        inner_text = line_text[1:-1].strip()
        prefix_match = _DIRECTION_PREFIX_PATTERN.match(inner_text)
        if prefix_match:
            direction_type = _TYPES_BY_PREFIX[prefix_match.group(1).lower()]
            return ScriptLine(text=f"({inner_text[prefix_match.end() :]})", source_element_type=direction_type)
        return ScriptLine(text=line_text, source_element_type=PARENTHETICAL_TYPE)
    return ScriptLine(text=line_text, source_element_type=DIALOGUE_TYPE)


def _read_paragraph_line(line_text: str) -> ScriptLine:
    """A line outside a speech: heading, note, sound, music, forced action or action."""
    note_match = _NOTE_PATTERN.match(line_text)
    if note_match:
        return ScriptLine(text=note_match.group(1).strip(), source_element_type=NOTE_TYPE)
    if line_text.startswith("=") and not line_text.startswith("=="):
        return ScriptLine(text=line_text[1:].strip(), source_element_type=NOTE_TYPE)
    if line_text.startswith("#"):
        return ScriptLine(text=line_text.lstrip("#").strip(), source_element_type=SCENE_HEADING_TYPE)
    if line_text.startswith(".") and not line_text.startswith(".."):
        return ScriptLine(text=line_text[1:].strip(), source_element_type=SCENE_HEADING_TYPE)
    if _SCENE_HEADING_PATTERN.match(line_text):
        return ScriptLine(text=line_text, source_element_type=SCENE_HEADING_TYPE)
    is_forced_action = line_text.startswith("!")
    action_text = line_text[1:].strip() if is_forced_action else line_text
    prefix_match = _DIRECTION_PREFIX_PATTERN.match(action_text)
    if prefix_match:
        direction_type = _TYPES_BY_PREFIX[prefix_match.group(1).lower()]
        return ScriptLine(text=action_text[prefix_match.end() :], source_element_type=direction_type)
    return ScriptLine(text=action_text, source_element_type=INDICATION_TYPE if is_forced_action else ACTION_TYPE)
