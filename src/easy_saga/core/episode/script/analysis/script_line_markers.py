"""Simple checks on a line: heading, writer's note, direction look, direction over several lines."""

import re

from easy_saga.core.episode.script.analysis.direction_classification import classify_direction_text
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine

# "SEQUENCE 01", "Scène 3", "Episode 1 :", "CHAPITRE II", "Act 2"...
_SCENE_HEADING_PATTERN = re.compile(
    r"^\s*(s[ée]quence|sc[èe]ne|chapitre|partie|[ée]pisode|acte|chapter|part|episode|act)\b",
    re.IGNORECASE,
)
# Word heading styles in English and French ("Heading 3", "Titre 2").
_HEADING_STYLE_PATTERN = re.compile(r"^(heading|titre)\s*\d", re.IGNORECASE)
_MAX_HEADING_WORDS = 8
_NOTE_PREFIX = "//"
# Opening character -> closing character of a direction written in brackets.
# "<explosion>" is how some writers note their sound design.
# The one set of direction brackets: a whole line, a part of a dialog, a correction and a subtitle all use it.
DIRECTION_ENCLOSURES = {"(": ")", "[": "]", "{": "}", "<": ">"}
# A direction opened and not closed on its line is looked for over at most this many more lines.
_MAX_DIRECTION_CONTINUATION_LINES = 10


def is_scene_heading(script_line: ScriptLine) -> bool:
    """True for a heading: a Word heading style, or a short "Sequence 1"-like line."""
    if _HEADING_STYLE_PATTERN.match(script_line.style_name):
        return True
    is_short = len(script_line.text.split()) <= _MAX_HEADING_WORDS
    return is_short and bool(_SCENE_HEADING_PATTERN.match(script_line.text))


def is_writer_note(script_line: ScriptLine) -> bool:
    """True for a writer's comment line such as "// idea for later"."""
    return script_line.text.lstrip().startswith(_NOTE_PREFIX)


def is_enclosed_direction(script_line: ScriptLine) -> bool:
    """True if the whole line is a direction: inside brackets/parentheses, or entirely italic.

    "(Par un mégaphone) Chers élèves…" is not enclosed: it is an indication followed by dialog.
    """
    if script_line.is_italic:
        return True
    stripped_text = script_line.text.strip()
    if not stripped_text:
        return False
    closing_character = DIRECTION_ENCLOSURES.get(stripped_text[0])
    return closing_character is not None and stripped_text.endswith(closing_character)


def looks_like_direction(script_line: ScriptLine) -> bool:
    """True if the line is enclosed/italic, or names a sound or a music ("Bruitage de porte")."""
    if is_enclosed_direction(script_line):
        return True
    direction_type, _is_doubtful = classify_direction_text(script_line.text)
    return direction_type != ScriptElementType.INDICATION


def find_multiline_direction_lines(lines: tuple[ScriptLine, ...]) -> set[int]:
    """Indexes of the lines of directions written over several paragraphs: "[On voit…" … "…le canap’]".

    A line starting with "(", "[", "{" or "<" that does not close it opens such a direction; it ends on the
    line that closes it. A blank line, or no closing within a few lines, means it was a typo: no direction.
    """
    direction_line_indexes: set[int] = set()
    for line_index, script_line in enumerate(lines):
        if line_index in direction_line_indexes:
            continue
        closing_line_index = _find_closing_line_index(lines, line_index)
        if closing_line_index is not None:
            direction_line_indexes.update(range(line_index, closing_line_index + 1))
    return direction_line_indexes


def _find_closing_line_index(lines: tuple[ScriptLine, ...], opening_line_index: int) -> int | None:
    """The line closing the bracket left open by this line, or None (closed on the line, or never)."""
    stripped_text = lines[opening_line_index].text.strip()
    closing_character = DIRECTION_ENCLOSURES.get(stripped_text[:1])
    if closing_character is None:
        return None
    opening_character = stripped_text[0]
    open_count = stripped_text.count(opening_character) - stripped_text.count(closing_character)
    if open_count <= 0:
        return None
    last_line_index = min(len(lines) - 1, opening_line_index + _MAX_DIRECTION_CONTINUATION_LINES)
    for line_index in range(opening_line_index + 1, last_line_index + 1):
        line_text = lines[line_index].text
        if not line_text.strip():
            return None
        open_count += line_text.count(opening_character) - line_text.count(closing_character)
        if open_count <= 0:
            return line_index
    return None
