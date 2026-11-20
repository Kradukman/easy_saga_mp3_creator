"""Reader for plain text based script formats: .txt and .md (and the text of .fountain files).

Plain text has no layout information: only the text itself is kept. In Markdown, a heading ("## Séquence 2")
becomes its text with a heading style ("Heading 2"), which the classifier reads as a scene, like a Word heading;
a "# Title" (level 1) keeps no style: it is a scene only when it reads like one ("# Séquence 1"), else the title.
"""

import re
from pathlib import Path

from easy_saga.core.episode.script.script_line import ScriptLine

# Tried in order. "utf-8-sig" also strips the BOM some Windows editors add;
# "cp1252" covers older French scripts saved by Windows tools.
_TEXT_ENCODINGS_TO_TRY = ("utf-8-sig", "cp1252")
# A Markdown heading: its level (number of #) and its text.
_MARKDOWN_HEADING_PATTERN = re.compile(r"^\s*(#{1,6})\s+(\S.*?)\s*#*\s*$")


def read_plain_text_file(path: Path) -> list[ScriptLine]:
    """Return the lines of a plain text file, guessing its encoding.

    Raises:
        UnicodeDecodeError: if none of the known encodings can decode the file.
    """
    file_text = _decode_with_known_encodings(path.read_bytes())
    return [ScriptLine(text=line_text) for line_text in _normalize_line_endings(file_text).split("\n")]


def read_markdown_file(path: Path) -> list[ScriptLine]:
    """The lines of a Markdown file; its headings without their "#", with a heading style from level 2."""
    return [_read_markdown_heading(script_line) for script_line in read_plain_text_file(path)]


def _read_markdown_heading(script_line: ScriptLine) -> ScriptLine:
    heading_match = _MARKDOWN_HEADING_PATTERN.match(script_line.text)
    if heading_match is None:
        return script_line
    heading_level, heading_text = len(heading_match.group(1)), heading_match.group(2)
    return ScriptLine(text=heading_text, style_name=f"Heading {heading_level}" if heading_level >= 2 else "")


def _decode_with_known_encodings(raw_bytes: bytes) -> str:
    """Decode with the first encoding that works; the last one raises if it also fails."""
    for encoding in _TEXT_ENCODINGS_TO_TRY[:-1]:
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode(_TEXT_ENCODINGS_TO_TRY[-1])


def _normalize_line_endings(text: str) -> str:
    """Convert Windows and old Mac line endings to "\\n"."""
    return text.replace("\r\n", "\n").replace("\r", "\n")
