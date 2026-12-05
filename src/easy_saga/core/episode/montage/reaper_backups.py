"""The copies of Reaper projects the Easy Saga project keeps (`reaper_backups/<episode id>/<name> <date>.rpp`).

A copy is made before Edit and Mix ▸ Ongoing tidies a project, when Edit and Mix ▸ Before generates one, and before a
backup is restored over a project. `list_project_backups` finds a project's copies again (newest first), so a project
that was lost or spoiled can be restored.
"""

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from easy_saga.core.common.file_writing import FILE_DATE_FORMAT, list_dated_copies
from easy_saga.core.episode.montage.reaper_project_tidying import REAPER_BACKUPS_FOLDER_NAME, build_backup_path


@dataclass(frozen=True)
class ProjectBackup:
    """A copy of a Reaper project and when it was made."""

    path: Path
    moment: datetime


def back_up_reaper_project(project_folder: Path, episode_id: str, reaper_project_path: Path, moment: datetime) -> Path:
    """Copy the project into the episode's backups; its path.

    Raises:
        OSError: the folder could not be made or the project could not be copied.
    """
    backup_path = build_backup_path(project_folder, episode_id, reaper_project_path, moment)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(reaper_project_path, backup_path)
    return backup_path


def list_project_backups(project_folder: Path, episode_id: str, reaper_project_path: Path) -> list[ProjectBackup]:
    """The episode's backups of this project (same name, then its date: see `build_backup_path`), newest first."""
    backups_folder = project_folder / REAPER_BACKUPS_FOLDER_NAME / episode_id
    copies = list_dated_copies(
        backups_folder, f"{reaper_project_path.stem} ", FILE_DATE_FORMAT, reaper_project_path.suffix
    )
    backups = [ProjectBackup(backup_path, moment) for moment, backup_path in copies]
    return sorted(backups, key=lambda backup: backup.moment, reverse=True)
