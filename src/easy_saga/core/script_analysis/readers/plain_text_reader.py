"""Reader for plain text based script formats: .txt and .md (and the text of .fountain files).

Plain text has no layout information: only the text itself is kept. Markdown
syntax ("#" headings...) is interpreted later by the classifier, from the text.
"""

from pathlib import Path

from easy_saga.core.script_analysis.script_line import ScriptLine

# Tried in order. "utf-8-sig" also strips the BOM some Windows editors add;
# "cp1252" covers older French scripts saved by Windows tools.
_TEXT_ENCODINGS_TO_TRY = ("utf-8-sig", "cp1252")


def read_plain_text_file(path: Path) -> list[ScriptLine]:
    """Return the lines of a plain text file, guessing its encoding.

    Raises:
        UnicodeDecodeError: if none of the known encodings can decode the file.
    """
    file_text = _decode_with_known_encodings(path.read_bytes())
    return [ScriptLine(text=line_text) for line_text in _normalize_line_endings(file_text).split("\n")]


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
