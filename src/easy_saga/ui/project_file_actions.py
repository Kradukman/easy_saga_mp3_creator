"""File ▸ New / Open / Open recent / Save project: the dialogs and messages around the project folder (a .esaga folder).

`ProjectFileActions` asks the user and tells what went wrong; `ProjectController` reads and writes.
A saved project is saved again before it is closed; an untitled one asks. `project_shown` asks the window to
show the project's current episode.
"""

from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMenu, QMessageBox

from easy_saga.core.common.file_writing import make_safe_file_stem, with_extension
from easy_saga.core.project.project_storage import PROJECT_FOLDER_SUFFIX, ProjectFileError, is_project_folder
from easy_saga.ui.project_controller import LAST_PROJECT_FOLDER_SETTING, ProjectController
from easy_saga.ui.recent_projects import clear_recent_projects, get_recent_project_label, list_recent_projects

STATUS_MESSAGE_MILLISECONDS = 4000


class ProjectFileActions(QObject):
    """New, open, save, save as, the question about unsaved changes, reopening the last project."""

    project_shown = Signal()  # a new or opened project: show its current episode

    def __init__(self, window: QMainWindow, project_controller: ProjectController) -> None:
        super().__init__(window)
        self._window = window
        self._project_controller = project_controller
        project_controller.autosave_failed.connect(self._on_autosave_failed)

    def new_project(self) -> None:
        """Start a new project, after asking about the unsaved changes."""
        if self.confirm_unsaved_changes():
            self._project_controller.new_project(self.tr("Untitled project"))
            self.project_shown.emit()

    def choose_project_to_open(self) -> None:
        """File ▸ Open project…: choose a project folder (.esaga)."""
        if not self.confirm_unsaved_changes():
            return
        chosen_folder = QFileDialog.getExistingDirectory(
            self._window, self.tr("Open project (a .esaga folder)"), self._get_projects_folder()
        )
        if chosen_folder:
            self.open_project(Path(chosen_folder))

    def fill_recent_menu(self, recent_menu: QMenu) -> None:
        """File ▸ Open recent, built each time it opens: the recent projects still on disk, then Clear menu."""
        recent_menu.clear()
        recent_folders = list_recent_projects()
        if not recent_folders:
            recent_menu.addAction(self.tr("No recent projects")).setEnabled(False)
            return
        for project_folder in recent_folders:
            recent_action = recent_menu.addAction(get_recent_project_label(project_folder, recent_folders))
            recent_action.setToolTip(str(project_folder))
            recent_action.triggered.connect(lambda _checked=False, folder=project_folder: self.open_recent(folder))
        recent_menu.setToolTipsVisible(True)
        recent_menu.addSeparator()
        recent_menu.addAction(self.tr("Clear menu")).triggered.connect(clear_recent_projects)

    def open_recent(self, project_folder: Path) -> None:
        """A project chosen in File ▸ Open recent (the open one is saved, or asked about, first)."""
        if self.confirm_unsaved_changes():
            self.open_project(project_folder)

    def open_project(self, project_folder: Path) -> bool:
        """Show a saved project; tell the user what could not be read."""
        if not is_project_folder(project_folder):
            self._warn(
                self.tr("Cannot open project"), self.tr("{0} is not a project folder.").format(project_folder.name)
            )
            return False
        try:
            loaded_project = self._project_controller.open_project(project_folder)
        except ProjectFileError as error:
            self._warn(
                self.tr("Cannot open project"),
                self.tr("{0} could not be read:\n{1}").format(project_folder.name, error),
            )
            return False
        if loaded_project.unreadable_episode_files:
            self._warn(
                self.tr("Damaged episodes"),
                self.tr("These episode files could not be read and were left out:\n{0}").format(
                    "\n".join(loaded_project.unreadable_episode_files)
                ),
            )
        self.project_shown.emit()
        return True

    def reopen_last_project(self) -> None:
        """Open the project of the previous session, if it is still there."""
        last_folder = QSettings().value(LAST_PROJECT_FOLDER_SETTING, "")
        if last_folder and is_project_folder(Path(last_folder)):
            self.open_project(Path(last_folder))

    def save_project(self) -> bool:
        """File ▸ Save project: in its folder, or ask for one the first time."""
        if self._project_controller.project_folder is None:
            return self.save_project_as()
        return self._save_project_in(None)

    def save_project_as(self) -> bool:
        """File ▸ Save project as…: a new project folder (name.esaga)."""
        default_stem = make_safe_file_stem(self._project_controller.get_project_name()) or self.tr("Project")
        default_path = Path(self._get_projects_folder()) / (default_stem + PROJECT_FOLDER_SUFFIX)
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self._window,
            self.tr("Save project"),
            str(default_path),
            self.tr("Easy Saga projects (*{0})").format(PROJECT_FOLDER_SUFFIX),
        )
        if not chosen_path:
            return False
        project_folder = with_extension(Path(chosen_path), PROJECT_FOLDER_SUFFIX)
        if project_folder.is_file():
            self._warn(
                self.tr("Cannot save project"),
                self.tr("{0} is a file, not a project folder.").format(project_folder.name),
            )
            return False
        return self._save_project_in(project_folder)

    def confirm_unsaved_changes(self) -> bool:
        """Before closing the project: a saved project is just saved; an untitled one asks. False means cancel."""
        if not self._project_controller.has_unsaved_changes():
            return True
        if self._project_controller.project_folder is not None:
            return self.save_project()
        answer = QMessageBox.question(
            self._window,
            self.tr("Unsaved project"),
            self.tr("Save the project “{0}”?").format(self._project_controller.get_project_name()),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save_project_as()
        return answer == QMessageBox.StandardButton.Discard

    def _save_project_in(self, project_folder: Path | None) -> bool:
        try:
            self._project_controller.save(project_folder)
        except OSError as error:
            self._warn(self.tr("Cannot save project"), self.tr("The project could not be written:\n{0}").format(error))
            return False
        self._window.statusBar().showMessage(self.tr("Project saved"), STATUS_MESSAGE_MILLISECONDS)
        return True

    def _get_projects_folder(self) -> str:
        """Folder proposed in the project dialogs: the one of the last project."""
        last_folder = QSettings().value(LAST_PROJECT_FOLDER_SETTING, "")
        return str(Path(last_folder).parent) if last_folder else str(Path.home())

    def _on_autosave_failed(self, error_message: str) -> None:
        self._window.statusBar().showMessage(self.tr("Automatic save failed: {0}").format(error_message))

    def _warn(self, title: str, message: str) -> None:
        QMessageBox.warning(self._window, title, message)
