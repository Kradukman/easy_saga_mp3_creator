"""Files written whole or not at all, and JSON files read with a fallback, one way.

A file is written next to itself first (".tmp"), then renamed over the old one: a crash or a full disk while writing
leaves the old file whole, never half of the new one. Used for the project and episode files, the transcripts, the
sound library list, the Reaper file list, the AI cache, the waveform cache, the Reaper projects, the script exports
and Reaper's own reaper.ini.

Also how a dated copy is named (`format_file_date`: the configuration's history, the Reaper project backups), how the
dated copies of a file are found again (`list_dated_copies`: those backups, Reaper's own timestamped copies) and a name
not taken yet (`find_free_path`: "Episode 1 tidied 2.rpp").

And a file name made from the user's text, valid on macOS, Windows and Linux (`make_safe_file_stem`: an episode title
"Acte 1 : Départ ?"), with its extension added, never cutting a dotted title (`with_extension`: "Ep 1.5" + ".rpp").
"""

import json
import logging
import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import IO

_logger = logging.getLogger(__name__)
TEMPORARY_SUFFIX = ".tmp"
FILE_DATE_FORMAT = "%Y%m%d-%H%M%S-%f"  # sorts in time order, and never twice the same
# Characters Windows refuses in a file name (and "/" everywhere), and the control characters.
_UNSAFE_FILE_NAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_UNSAFE_CHARACTER_REPLACEMENT = "-"
# Names Windows keeps for its devices, whatever their extension ("CON.txt" cannot be created).
_RESERVED_WINDOWS_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }
)


def write_file_atomically(file_path: Path, write_content: Callable[[IO[bytes]], None]) -> None:
    """`write_content` writes into the temporary file; it then replaces `file_path` (its folder is made if needed).

    Raises:
        OSError: the file could not be written (the old one is unchanged, the temporary one removed).
    """
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = file_path.with_name(file_path.name + TEMPORARY_SUFFIX)
    try:
        with temporary_path.open("wb") as temporary_file:
            write_content(temporary_file)
        os.replace(temporary_path, file_path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def write_text_atomically(file_path: Path, text: str, encoding: str = "utf-8", errors: str = "strict") -> None:
    """Write `text` whole or not at all (see `write_file_atomically`). `errors` is `str.encode`'s: "surrogateescape"
    writes back the bytes a file read with it could not decode (another program's file, kept as it was)."""
    write_file_atomically(file_path, lambda temporary_file: temporary_file.write(text.encode(encoding, errors)))


def write_json_atomically(file_path: Path, json_content: object, indent: int | None = None) -> None:
    """Write `json_content` as JSON, whole or not at all (see `write_file_atomically`)."""
    write_text_atomically(file_path, json.dumps(json_content, ensure_ascii=False, indent=indent))


def read_json_or_none(file_path: Path, description: str) -> object | None:
    """The file's JSON content, or None when it is missing or unreadable (logged with `description`: "AI cache")."""
    if not file_path.is_file():
        return None
    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        _logger.warning("Cannot read the %s %s: %s", description, file_path, error)
        return None


def format_file_date(moment: datetime) -> str:
    """The moment as written in a file name (`FILE_DATE_FORMAT`)."""
    return moment.strftime(FILE_DATE_FORMAT)


def list_dated_copies(folder: Path, name_start: str, date_format: str, suffix: str) -> list[tuple[datetime, Path]]:
    """The files of `folder` named `<name_start><date><suffix>` (the date in `date_format`), each with its date, in no
    order. A file whose name only starts the same (another project, a file put there by the user) is left out."""
    if not folder.is_dir():
        return []
    copies = []
    for copy_path in folder.iterdir():
        if copy_path.suffix != suffix or not copy_path.stem.startswith(name_start):
            continue
        try:
            moment = datetime.strptime(copy_path.stem.removeprefix(name_start), date_format)
        except ValueError:
            continue
        copies.append((moment, copy_path))
    return copies


def make_safe_file_stem(text: str) -> str:
    """`text` as a file name valid on every system: the characters Windows refuses become "-", the dots and spaces
    Windows drops at the end are removed, a Windows device name ("CON") gets a "_" before it. Empty if nothing is left
    (the caller proposes its own name then)."""
    safe_stem = _UNSAFE_FILE_NAME_CHARACTERS.sub(_UNSAFE_CHARACTER_REPLACEMENT, text).strip().rstrip(". ")
    if safe_stem.upper() in _RESERVED_WINDOWS_NAMES:
        return f"_{safe_stem}"
    return safe_stem


def with_extension(path: Path, extension: str) -> Path:
    """`path` ending with `extension` (".rpp"): kept when it already does (any case), else the extension is added
    after the whole name, so a dotted name keeps its end ("Ep 1.5" → "Ep 1.5.rpp", not "Ep 1.rpp")."""
    if path.suffix.lower() == extension.lower():
        return path
    return path.with_name(path.name + extension)


def find_free_path(wished_path: Path, number_format: str = " {0}") -> Path:
    """`wished_path` when nothing is there, else the first free "<stem> 2<suffix>", "<stem> 3<suffix>"…
    (`number_format` writes the number after the stem: "_v{0}" gives "<stem>_v2<suffix>")."""
    free_path = wished_path
    number = 2
    while free_path.exists():
        free_path = wished_path.with_name(f"{wished_path.stem}{number_format.format(number)}{wished_path.suffix}")
        number += 1
    return free_path
