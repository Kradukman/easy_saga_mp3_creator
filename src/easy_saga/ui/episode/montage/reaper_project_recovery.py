"""Finding a Reaper project again from Edit and Mix ▸ Ongoing: choosing one (Choose…, Browse… for a project that is
gone) and restoring one of the copies the Easy Saga project keeps (`core/episode/montage/reaper_backups.py`).

Restoring copies the backup back where the project was (the backup stays as it is); if that folder is gone too, the
user chooses where. A project still there is replaced only after the user agrees, and is copied into the backups
first.
"""

import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QDateTime, QLocale
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from easy_saga.core.episode.montage.reaper_backups import ProjectBackup, back_up_reaper_project


def ask_reaper_project_path(parent: QWidget, title: str, start_folder: str) -> Path | None:
    """A Reaper project the user picks (None: cancelled)."""
    chosen_path, _selected_filter = QFileDialog.getOpenFileName(parent, title, start_folder, _get_file_filter())
    return Path(chosen_path) if chosen_path else None


def restore_backup(
    parent: QWidget, project_folder: Path, episode_id: str, project_path: Path, backup: ProjectBackup
) -> Path | None:
    """Copy `backup` back to `project_path` (or where the user chooses when its folder is gone); the restored path, or
    None (cancelled, or failed: the user was told)."""
    restored_path = _choose_restored_path(parent, project_path)
    if restored_path is None:
        return None
    try:
        if restored_path.exists():
            if not _confirm_replacement(parent, restored_path, backup):
                return None
            back_up_reaper_project(project_folder, episode_id, restored_path, datetime.now())
        shutil.copy2(backup.path, restored_path)
    except OSError as error:
        QMessageBox.warning(
            parent,
            QCoreApplication.translate("ReaperProjectRecovery", "Restore the backup"),
            QCoreApplication.translate("ReaperProjectRecovery", "{0} could not be restored:\n{1}").format(
                restored_path.name, error
            ),
        )
        return None
    return restored_path


def _choose_restored_path(parent: QWidget, project_path: Path) -> Path | None:
    """Where the project was, when its folder is still there; else where the user chooses."""
    if project_path.parent.is_dir():
        return project_path
    chosen_path, _selected_filter = QFileDialog.getSaveFileName(
        parent,
        QCoreApplication.translate("ReaperProjectRecovery", "Restore the backup"),
        str(Path.home() / project_path.name),
        _get_file_filter(),
    )
    return Path(chosen_path) if chosen_path else None


def _confirm_replacement(parent: QWidget, restored_path: Path, backup: ProjectBackup) -> bool:
    backup_date = QLocale().toString(QDateTime(backup.moment), QLocale.FormatType.ShortFormat)
    answer = QMessageBox.question(
        parent,
        QCoreApplication.translate("ReaperProjectRecovery", "Restore the backup"),
        QCoreApplication.translate(
            "ReaperProjectRecovery", "Replace {0} with the backup of {1}? The project as it is now is backed up first."
        ).format(restored_path.name, backup_date),
    )
    return answer == QMessageBox.StandardButton.Yes


def _get_file_filter() -> str:
    return QCoreApplication.translate("ReaperProjectRecovery", "Reaper projects (*.rpp)")
