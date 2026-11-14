"""Data object describing a script file once it has been read."""

from dataclasses import dataclass
from pathlib import Path

from easy_saga.core.script_analysis.script_line import ScriptLine


@dataclass(frozen=True)
class LoadedScript:
    """Content of a script file, independent of its original format.

    Attributes:
        source_path: Path of the file the script was read from.
        file_format: Lower-case extension without the dot (e.g. "docx", "fountain").
        lines: Script lines in reading order, with their layout clues.
    """

    source_path: Path
    file_format: str
    lines: tuple[ScriptLine, ...]

    @property
    def text(self) -> str:
        """Full plain text of the script, lines separated by "\\n"."""
        return "\n".join(script_line.text for script_line in self.lines)
