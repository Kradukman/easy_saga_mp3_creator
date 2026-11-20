"""Entry point to read a script file of any supported format.

To support a new format: add a reader module in `readers/` and one line in
`SCRIPT_READERS_BY_EXTENSION`. The UI builds its drop and file-dialog filters
from `SUPPORTED_SCRIPT_EXTENSIONS`, so nothing else has to change.
"""

from collections.abc import Callable
from pathlib import Path

from easy_saga.core.episode.script.loaded_script import LoadedScript
from easy_saga.core.episode.script.loading.readers.docx_reader import read_docx_file
from easy_saga.core.episode.script.loading.readers.fdx_reader import read_fdx_file
from easy_saga.core.episode.script.loading.readers.fountain_reader import read_fountain_file
from easy_saga.core.episode.script.loading.readers.odt_reader import read_odt_file
from easy_saga.core.episode.script.loading.readers.pdf_reader import read_pdf_file
from easy_saga.core.episode.script.loading.readers.plain_text_reader import read_markdown_file, read_plain_text_file
from easy_saga.core.episode.script.loading.readers.rtf_reader import read_rtf_file
from easy_saga.core.episode.script.script_line import ScriptLine

# Extension (lower case, without the dot) -> function returning the file lines with layout clues.
SCRIPT_READERS_BY_EXTENSION: dict[str, Callable[[Path], list[ScriptLine]]] = {
    "docx": read_docx_file,
    "odt": read_odt_file,
    "pdf": read_pdf_file,
    "txt": read_plain_text_file,
    "md": read_markdown_file,
    "fountain": read_fountain_file,
    "fdx": read_fdx_file,
    "rtf": read_rtf_file,
    "rtfd": read_rtf_file,
}

SUPPORTED_SCRIPT_EXTENSIONS: tuple[str, ...] = tuple(SCRIPT_READERS_BY_EXTENSION)


class UnsupportedScriptFormatError(ValueError):
    """Raised when a file extension has no registered script reader."""


def get_script_file_extension(path: Path) -> str:
    """Return the extension of `path` in lower case, without the dot."""
    return path.suffix.lower().lstrip(".")


def is_supported_script_file(path: Path) -> bool:
    """Tell whether `path` has an extension that `load_script` can read."""
    return get_script_file_extension(path) in SCRIPT_READERS_BY_EXTENSION


def load_script(path: Path) -> LoadedScript:
    """Read a script file and return its lines with their layout clues.

    Raises:
        UnsupportedScriptFormatError: if the extension is not supported.
        OSError, ValueError: if the file cannot be read or is corrupted.
    """
    path = Path(path)
    file_format = get_script_file_extension(path)
    read_script_lines = SCRIPT_READERS_BY_EXTENSION.get(file_format)
    if read_script_lines is None:
        raise UnsupportedScriptFormatError(f"Unsupported script format: .{file_format}")
    script_lines = tuple(read_script_lines(path))
    return LoadedScript(source_path=path, file_format=file_format, lines=script_lines)
