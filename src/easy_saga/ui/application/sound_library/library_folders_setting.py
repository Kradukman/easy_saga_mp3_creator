"""The folders of the sound library, kept per computer in QSettings (shared by every project), in the order added.

A folder that is gone (moved, deleted) is dropped when the list is read. A folder already in the library, or inside
one that is, is not added again (its sounds are already listed); a folder holding ones already listed replaces them.
"""

from pathlib import Path

from PySide6.QtCore import QSettings

LIBRARY_FOLDERS_SETTING = "sound_library/folders"


def list_library_folders() -> list[Path]:
    """The library folders still on disk (the missing ones are forgotten)."""
    saved_folders = _read_library_folders()
    existing_folders = [folder for folder in saved_folders if folder.is_dir()]
    if existing_folders != saved_folders:
        _write_library_folders(existing_folders)
    return existing_folders


def add_library_folder(folder_path: Path) -> bool:
    """Add `folder_path` to the library; False if it is already in it (itself or a folder holding it)."""
    saved_folders = _read_library_folders()
    if any(folder_path.is_relative_to(saved_folder) for saved_folder in saved_folders):
        return False
    kept_folders = [saved_folder for saved_folder in saved_folders if not saved_folder.is_relative_to(folder_path)]
    _write_library_folders([*kept_folders, folder_path])
    return True


def remove_library_folder(folder_path: Path) -> None:
    """Remove a folder from the library (saved)."""
    _write_library_folders([folder for folder in _read_library_folders() if folder != folder_path])


def _read_library_folders() -> list[Path]:
    saved_value = QSettings().value(LIBRARY_FOLDERS_SETTING, [])
    # QSettings gives back a single string when one value was saved, and None for an empty list on some platforms.
    if isinstance(saved_value, str):
        saved_value = [saved_value]
    return [Path(saved_folder) for saved_folder in saved_value or []]


def _write_library_folders(library_folders: list[Path]) -> None:
    QSettings().setValue(LIBRARY_FOLDERS_SETTING, [str(folder) for folder in library_folders])
