"""Reader for Rich Text Format scripts: .rtf files and macOS TextEdit .rtfd bundles.

Only the text is kept (no layout clues): RTF scripts seen so far mark characters
with UPPERCASE names on their own line, which the classifier reads from the text.
"""

from pathlib import Path

from striprtf.striprtf import rtf_to_text

from easy_saga.core.script_analysis.script_line import ScriptLine

# A .rtfd "file" is a folder holding the text in this file, next to its images.
_RTFD_TEXT_FILE_NAME = "TXT.rtf"


def read_rtf_file(path: Path) -> list[ScriptLine]:
    """Return the lines of an .rtf file or of the text inside an .rtfd bundle."""
    rtf_file_path = path / _RTFD_TEXT_FILE_NAME if path.is_dir() else path
    # RTF is 7-bit ASCII: accents are escaped (\'e9), so any 8-bit-safe decoding works.
    rtf_source = rtf_file_path.read_bytes().decode("latin-1")
    script_text = rtf_to_text(rtf_source, errors="ignore")
    return [ScriptLine(text=line_text) for line_text in script_text.split("\n")]
