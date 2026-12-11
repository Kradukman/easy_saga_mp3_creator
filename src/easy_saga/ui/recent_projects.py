"""The projects opened or saved last, for File ▸ Open recent (kept per computer in QSettings, newest first).

A folder that is gone (moved, deleted) is dropped when the list is read. Two projects with the same name are told
apart by their parent folder in the menu.
"""

from pathlib import Path

from PySide6.QtCore import QSettings

from easy_saga.core.project.project_storage import PROJECT_FOLDER_SUFFIX, is_project_folder

RECENT_PROJECTS_SETTING = "project/recent_folders"
LARGEST_RECENT_PROJECT_COUNT = 10


def remember_recent_project(project_folder: Path) -> None:
    """Put `project_folder` first in the list (once), keeping the 10 newest."""
    other_folders = [folder for folder in _read_recent_folders() if folder != project_folder]
    _write_recent_folders([project_folder, *other_folders][:LARGEST_RECENT_PROJECT_COUNT])


def list_recent_projects() -> list[Path]:
    """The recent project folders still on disk, newest first (the missing ones are forgotten)."""
    saved_folders = _read_recent_folders()
    existing_folders = [folder for folder in saved_folders if is_project_folder(folder)]
    if existing_folders != saved_folders:
        _write_recent_folders(existing_folders)
    return existing_folders


def clear_recent_projects() -> None:
    """Forget the recent projects."""
    QSettings().remove(RECENT_PROJECTS_SETTING)


def get_recent_project_label(project_folder: Path, all_folders: list[Path]) -> str:
    """The name shown in the menu: the project's name, with its parent folder when another project has the same."""
    project_name = _get_project_name(project_folder)
    same_name_count = sum(1 for folder in all_folders if _get_project_name(folder) == project_name)
    if same_name_count > 1:
        return f"{project_name} — {project_folder.parent.name}"
    return project_name


def _get_project_name(project_folder: Path) -> str:
    return project_folder.name.removesuffix(PROJECT_FOLDER_SUFFIX)


def _read_recent_folders() -> list[Path]:
    saved_value = QSettings().value(RECENT_PROJECTS_SETTING, [])
    saved_paths = [saved_value] if isinstance(saved_value, str) else list(saved_value or [])  # one item: a str
    return [Path(saved_path) for saved_path in saved_paths if saved_path]


def _write_recent_folders(project_folders: list[Path]) -> None:
    QSettings().setValue(RECENT_PROJECTS_SETTING, [str(folder) for folder in project_folders])
