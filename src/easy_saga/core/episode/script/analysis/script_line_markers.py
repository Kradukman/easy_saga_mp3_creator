"""Simple checks on a single line: heading, writer's note, direction look."""

import re

from easy_saga.core.episode.script.analysis.direction_classification import classify_direction_text
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine

# "SEQUENCE 01", "Scène 3", "Episode 1 :", "CHAPITRE II", "Act 2"...
_CHAPTER_HEADING_PATTERN = re.compile(
    r"^\s*(s[ée]quence|sc[èe]ne|chapitre|partie|[ée]pisode|acte|chapter|part|episode|act)\b",
    re.IGNORECASE,
)
# Word heading styles in English and French ("Heading 3", "Titre 2").
_HEADING_STYLE_PATTERN = re.compile(r"^(heading|titre)\s*\d", re.IGNORECASE)
_MAX_HEADING_WORDS = 8
_NOTE_PREFIX = "//"
# Opening character -> closing character of a direction written in brackets.
_DIRECTION_ENCLOSURES = {"(": ")", "[": "]", "{": "}"}


def is_chapter_heading(script_line: ScriptLine) -> bool:
    """True for a heading: a Word heading style, or a short "Sequence 1"-like line."""
    if _HEADING_STYLE_PATTERN.match(script_line.style_name):
        return True
    is_short = len(script_line.text.split()) <= _MAX_HEADING_WORDS
    return is_short and bool(_CHAPTER_HEADING_PATTERN.match(script_line.text))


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
    closing_character = _DIRECTION_ENCLOSURES.get(stripped_text[0])
    return closing_character is not None and stripped_text.endswith(closing_character)


def looks_like_direction(script_line: ScriptLine) -> bool:
    """True if the line is enclosed/italic, or names a sound or a music ("Bruitage de porte")."""
    if is_enclosed_direction(script_line):
        return True
    direction_type, _is_doubtful = classify_direction_text(script_line.text)
    return direction_type != ScriptElementType.INDICATION
