"""Make the sound library's file list a database of Reaper's Media Explorer.

Reaper keeps its databases in "<resource folder>/MediaDB/*.ReaperFileList" and lists them in reaper.ini, section
[reaper_sexplorer]: `NbShortcuts=N`, then `Shortcut<i>=<file name>` and `ShortcutT<i>=DB: <title>` for each entry.
Reaper rewrites reaper.ini when it quits: the file is only changed while Reaper is closed (else the change would be
lost). Every other line is kept as it was, with its line endings; the file is written whole or not at all, so a
crash while writing never leaves Reaper a half settings file.
"""

from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically

DATABASE_FILE_NAME = "EasySaga.ReaperFileList"
DATABASE_TITLE = "DB: Easy Saga sound library"
_EXPLORER_SECTION = "[reaper_sexplorer]"
_SHORTCUT_COUNT_KEY = "NbShortcuts="


def get_database_path(resource_folder: Path) -> Path:
    """Where Reaper keeps the sound library's Media Explorer database, in its resource folder."""
    return resource_folder / "MediaDB" / DATABASE_FILE_NAME


def is_database_registered(resource_folder: Path) -> bool:
    """True when Reaper's `reaper.ini` already lists the sound library's database."""
    ini_path = resource_folder / "reaper.ini"
    return ini_path.is_file() and f"={DATABASE_FILE_NAME}" in ini_path.read_text(encoding="utf-8", errors="replace")


def register_database(resource_folder: Path) -> bool:
    """Add the database to reaper.ini (once); False when it was already there."""
    ini_path = resource_folder / "reaper.ini"
    ini_text = ini_path.read_bytes().decode("utf-8", errors="surrogateescape")
    registered_text = add_database_to_ini(ini_text)
    if registered_text is None:
        return False
    write_text_atomically(ini_path, registered_text, errors="surrogateescape")
    return True


def add_database_to_ini(ini_text: str) -> str | None:
    """reaper.ini's text with the database listed in the Media Explorer, or None if it is already listed."""
    if f"={DATABASE_FILE_NAME}" in ini_text:
        return None
    line_ending = "\r\n" if "\r\n" in ini_text else "\n"
    lines = ini_text.splitlines()
    if _EXPLORER_SECTION not in lines:
        lines += [_EXPLORER_SECTION, f"{_SHORTCUT_COUNT_KEY}0"]
    section_start = lines.index(_EXPLORER_SECTION)
    section_end = next(
        (index for index in range(section_start + 1, len(lines)) if lines[index].startswith("[")), len(lines)
    )
    count_index = next(
        (index for index in range(section_start + 1, section_end) if lines[index].startswith(_SHORTCUT_COUNT_KEY)),
        None,
    )
    if count_index is None:
        lines.insert(section_start + 1, f"{_SHORTCUT_COUNT_KEY}0")
        count_index, section_end = section_start + 1, section_end + 1
    shortcut_number = int(lines[count_index].removeprefix(_SHORTCUT_COUNT_KEY) or 0)
    lines[count_index] = f"{_SHORTCUT_COUNT_KEY}{shortcut_number + 1}"
    lines[section_end:section_end] = [
        f"Shortcut{shortcut_number}={DATABASE_FILE_NAME}",
        f"ShortcutT{shortcut_number}={DATABASE_TITLE}",
    ]
    return line_ending.join(lines) + line_ending
