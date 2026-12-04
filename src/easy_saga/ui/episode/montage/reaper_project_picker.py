"""Choosing the Reaper project a tab of Edit and Mix works on (Ongoing, Mapping): Choose…, a drop, or a listed one.

The project is dropped on the tab (one `.rpp`), chosen (Choose…, from the folder used last), or opened from the
projects the app wrote for the episode (`generated_projects_list.py`: double-click, or drag; its menu finds a project
that is gone again, Browse…, or restores a copy the Easy Saga project keeps, `reaper_project_recovery.py`). The file is
read (`read_reaper_project`; an unreadable one is said) and `project_opened` tells the tab; `project_relocated` tells
the section the list's path changed.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from easy_saga.core.episode.montage.reaper_backups import ProjectBackup, list_project_backups
from easy_saga.core.episode.montage.reaper_project import REAPER_PROJECT_EXTENSION
from easy_saga.core.reaper.reaper_project_reading import ReaperProject, read_reaper_project
from easy_saga.ui.common.file_drop import FileDrop, list_local_dropped_paths
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.montage.generated_projects_list import GeneratedProjectsList
from easy_saga.ui.episode.montage.reaper_project_recovery import ask_reaper_project_path, restore_backup

LAST_TIDIED_FOLDER_SETTING = "montage/last_tidied_folder"  # the folder of the Reaper project opened last


def get_dropped_reaper_projects(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """One Reaper project file dragged (several: refused)."""
    dropped_paths = list_local_dropped_paths(
        event, lambda path: path.suffix.lower() == f".{REAPER_PROJECT_EXTENSION}" and path.is_file()
    )
    return dropped_paths if len(dropped_paths) == 1 else []


class ReaperProjectPicker(QWidget):
    """Choose… and the chosen file, the projects the app wrote; a drop on `drop_target` too."""

    project_opened = Signal()  # `project_path` and `project` are the project just read
    project_relocated = Signal(object, object)  # (old Path, new Path): a listed project found again or restored

    def __init__(
        self, drop_target: QWidget, read_episode_id: Callable[[], str], choose_title: Callable[[], str]
    ) -> None:
        """`choose_title`: the title of Choose…'s file dialog ("Tidy a Reaper project")."""
        super().__init__()
        self._read_episode_id = read_episode_id
        self._choose_title = choose_title
        self._project_folder: Path | None = None
        self.project_path: Path | None = None
        self.project: ReaperProject | None = None
        self.choose_button = QPushButton()
        self.choose_button.clicked.connect(self._on_choose_clicked)
        self.file_label = QLabel()
        self.file_label.setWordWrap(True)
        self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.drop = FileDrop(drop_target, get_dropped_reaper_projects)
        self.drop.files_dropped.connect(lambda paths: self.open_reaper_project(paths[0]))
        self.generated_projects = GeneratedProjectsList()
        self.generated_projects.project_chosen.connect(self.open_reaper_project)
        self.generated_projects.find_backups = self._find_backups
        self.generated_projects.reconnect_requested.connect(self._on_reconnect_requested)
        self.generated_projects.restore_requested.connect(self._on_restore_requested)
        file_row = QHBoxLayout()
        file_row.addWidget(self.choose_button)
        file_row.addWidget(self.file_label, stretch=1)
        picker_layout = QVBoxLayout(self)
        picker_layout.setContentsMargins(0, 0, 0, 0)
        picker_layout.addLayout(file_row)
        picker_layout.addWidget(self.generated_projects)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_project_folder(self, project_folder: Path | None) -> None:
        """The Easy Saga project's folder (None: not saved yet), where the copies of the Reaper projects are."""
        self._project_folder = project_folder

    def set_generated_projects(self, project_paths: tuple[str, ...]) -> None:
        """The Reaper projects the app wrote for the episode, the latest first: a double-click opens one."""
        self.generated_projects.set_project_paths(project_paths)

    def open_reaper_project(self, reaper_project_path: Path) -> None:
        """Read the project (an unreadable one is said, and the one open stays); `project_opened` when read."""
        try:
            reaper_project = read_reaper_project(reaper_project_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as error:
            QMessageBox.warning(
                self,
                self.tr("Cannot open the Reaper project"),
                self.tr("{0} could not be read:\n{1}").format(reaper_project_path.name, error),
            )
            return
        QSettings().setValue(LAST_TIDIED_FOLDER_SETTING, str(reaper_project_path.parent))
        self.project_path = reaper_project_path
        self.project = reaper_project
        self.file_label.setText(str(reaper_project_path))
        self.project_opened.emit()

    def retranslate(self) -> None:
        self.choose_button.setText(self.tr("Choose…"))
        if self.project_path is None:
            self.file_label.setText(self.tr("No Reaper project yet."))

    def _on_choose_clicked(self) -> None:
        last_folder = QSettings().value(LAST_TIDIED_FOLDER_SETTING, "", str)
        chosen_path = ask_reaper_project_path(self, self._choose_title(), last_folder)
        if chosen_path is not None:
            self.open_reaper_project(chosen_path)

    def _find_backups(self, project_path: Path) -> list[ProjectBackup]:
        """The copies the Easy Saga project keeps of a listed project (none while the project is not saved)."""
        if self._project_folder is None:
            return []
        return list_project_backups(self._project_folder, self._read_episode_id(), project_path)

    def _on_reconnect_requested(self, project_path: Path) -> None:
        """Browse…: where the project is now (from its old folder, if it is still there)."""
        is_old_folder_there = project_path.parent.is_dir()
        start_folder = (
            str(project_path.parent) if is_old_folder_there else QSettings().value(LAST_TIDIED_FOLDER_SETTING, "", str)
        )
        chosen_path = ask_reaper_project_path(
            self, self.tr("Where is {0} now?").format(project_path.name), start_folder
        )
        if chosen_path is not None:
            self._relocate(project_path, chosen_path)

    def _on_restore_requested(self, project_path: Path, backup: ProjectBackup) -> None:
        if self._project_folder is None:
            return
        restored_path = restore_backup(self, self._project_folder, self._read_episode_id(), project_path, backup)
        if restored_path is not None:
            self._relocate(project_path, restored_path)

    def _relocate(self, old_path: Path, new_path: Path) -> None:
        """The list points to the project's new place, and the project is opened there."""
        self.project_relocated.emit(old_path, new_path)
        self.open_reaper_project(new_path)
