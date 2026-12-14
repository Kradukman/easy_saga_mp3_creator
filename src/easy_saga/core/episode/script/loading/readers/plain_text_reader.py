"""Reader for plain text based script formats: .txt and .md (and the text of .fountain files).

Plain text has no layout information: only the text itself is kept. In Markdown, a heading ("## Séquence 2")
becomes its text with a heading style ("Heading 2"), which the classifier reads as a scene, like a Word heading;
a "# Title" (level 1) keeps no style: it is a scene only when it reads like one ("# Séquence 1"), else the title.
Some text files are hard-wrapped (every line cut at about the same width, e.g. 80 characters): a line whose
first word would have fitted at the end of the line above is marked `continues_previous_line`, and the
analysis joins the paragraph back (`paragraph_joining`).
"""

import itertools
import re
from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.script_line import ScriptLine

# Tried in order. "utf-8-sig" also strips the BOM some Windows editors add;
# "cp1252" covers older French scripts saved by Windows tools.
_TEXT_ENCODINGS_TO_TRY = ("utf-8-sig", "cp1252")
# A Markdown heading: its level (number of #) and its text.
_MARKDOWN_HEADING_PATTERN = re.compile(r"^\s*(#{1,6})\s+(\S.*?)\s*#*\s*$")
# A file is hard-wrapped when it is cut between these widths (short lines alone are not a wrap)…
_MIN_HARD_WRAP_WIDTH = 50
_MAX_HARD_WRAP_WIDTH = 100
# …and at least this share of its lines (and this many) end close to that width: real paragraphs vary.
_MIN_SHARE_OF_FULL_LINES = 0.3
_MIN_FULL_LINE_COUNT = 5
_FULL_LINE_MARGIN = 15


def read_plain_text_file(path: Path) -> list[ScriptLine]:
    """Return the lines of a plain text file, guessing its encoding.

    Raises:
        UnicodeDecodeError: if none of the known encodings can decode the file.
    """
    file_text = _decode_with_known_encodings(path.read_bytes())
    script_lines = [ScriptLine(text=line_text) for line_text in _normalize_line_endings(file_text).split("\n")]
    return _mark_hard_wrapped_lines(script_lines)


def read_markdown_file(path: Path) -> list[ScriptLine]:
    """The lines of a Markdown file; its headings without their "#", with a heading style from level 2."""
    return [_read_markdown_heading(script_line) for script_line in read_plain_text_file(path)]


def _read_markdown_heading(script_line: ScriptLine) -> ScriptLine:
    heading_match = _MARKDOWN_HEADING_PATTERN.match(script_line.text)
    if heading_match is None:
        return script_line
    heading_level, heading_text = len(heading_match.group(1)), heading_match.group(2)
    return ScriptLine(text=heading_text, style_name=f"Heading {heading_level}" if heading_level >= 2 else "")


def _mark_hard_wrapped_lines(script_lines: list[ScriptLine]) -> list[ScriptLine]:
    """Mark the lines a hard-wrapping editor cut out of the line above (nothing for a normal file)."""
    wrap_width = _find_hard_wrap_width(script_lines)
    if wrap_width is None:
        return script_lines
    marked_lines = script_lines[:1]
    for previous_line, script_line in itertools.pairwise(script_lines):
        if _is_cut_from(previous_line, script_line, wrap_width):
            script_line = replace(script_line, continues_previous_line=True)
        marked_lines.append(script_line)
    return marked_lines


def _find_hard_wrap_width(script_lines: list[ScriptLine]) -> int | None:
    """The width the file was cut at, or None when its lines are whole paragraphs."""
    line_lengths = [len(script_line.text.rstrip()) for script_line in script_lines if not script_line.is_blank]
    if not line_lengths or not _MIN_HARD_WRAP_WIDTH <= max(line_lengths) <= _MAX_HARD_WRAP_WIDTH:
        return None
    wrap_width = max(line_lengths)
    full_line_count = sum(1 for length in line_lengths if length >= wrap_width - _FULL_LINE_MARGIN)
    if full_line_count < _MIN_FULL_LINE_COUNT or full_line_count < len(line_lengths) * _MIN_SHARE_OF_FULL_LINES:
        return None
    return wrap_width


def _is_cut_from(previous_line: ScriptLine, script_line: ScriptLine, wrap_width: int) -> bool:
    """True if the first word of the line would not have fitted at the end of the line above."""
    if previous_line.is_blank or script_line.is_blank:
        return False
    first_word = script_line.text.split()[0]
    return len(previous_line.text.rstrip()) + 1 + len(first_word) > wrap_width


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
