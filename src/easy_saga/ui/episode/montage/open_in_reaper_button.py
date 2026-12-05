"""Edit and Mix's "Open in Reaper" button: Before's (once a project is generated) and Ongoing's (the project open).

It opens its project with the app the system gives `.rpp` files: Reaper once it is installed. It is shown only while
its project's file is there (the path in its tooltip); a project gone since is said, and the button hides; when no
app opens `.rpp` files, it asks whether Reaper is installed.
"""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QPushButton, QWidget

from easy_saga.ui.common.retranslation import follow_changes


class OpenInReaperButton(QPushButton):
    """Opens its project in Reaper; hidden without one."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project_path: Path | None = None
        self.setVisible(False)  # until a project is given
        self.clicked.connect(self._on_clicked)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_project(self, project_path: Path | None) -> None:
        """The project it opens; hidden without one, or when its file is gone."""
        self.project_path = project_path if project_path is not None and project_path.is_file() else None
        self.setVisible(self.project_path is not None)
        self.setToolTip(str(self.project_path or ""))

    def retranslate(self) -> None:
        self.setText(self.tr("Open in Reaper"))

    def _on_clicked(self) -> None:
        project_path = self.project_path
        if project_path is None:
            return
        if not project_path.is_file():
            QMessageBox.warning(
                self, self.tr("Open in Reaper"), self.tr("{0} no longer exists.").format(str(project_path))
            )
            self.show_project(None)
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(project_path))):
            QMessageBox.warning(
                self,
                self.tr("Open in Reaper"),
                self.tr("No application opens Reaper projects on this computer: is Reaper installed?"),
            )
