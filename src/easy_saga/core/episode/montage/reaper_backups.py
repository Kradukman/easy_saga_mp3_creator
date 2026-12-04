"""The copies of Reaper projects the Easy Saga project keeps (`reaper_backups/<episode id>/<name> <date>.rpp`).

A copy is made before Edit and Mix ▸ Ongoing tidies a project, when Edit and Mix ▸ Before generates one, and before a
backup is restored over a project. `list_project_backups` finds a project's copies again (newest first), so a project
that was lost or spoiled can be restored.
"""

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from easy_saga.core.common.file_writing import FILE_DATE_FORMAT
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
    if not backups_folder.is_dir():
        return []
    name_start = f"{reaper_project_path.stem} "
    backups = []
    for backup_path in backups_folder.iterdir():
        if backup_path.suffix != reaper_project_path.suffix or not backup_path.stem.startswith(name_start):
            continue
        try:
            moment = datetime.strptime(backup_path.stem.removeprefix(name_start), FILE_DATE_FORMAT)
        except ValueError:  # another project whose name starts the same, or a file the user put there
            continue
        backups.append(ProjectBackup(backup_path, moment))
    return sorted(backups, key=lambda backup: backup.moment, reverse=True)
