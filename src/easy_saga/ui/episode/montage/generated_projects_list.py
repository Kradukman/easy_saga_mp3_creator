"""Edit and Mix ▸ Ongoing: the Reaper projects the app wrote for the episode, to open one again without looking for it.

The list holds the projects generated in the Before tab and those Tidy wrote as new files (`Episode.
montage_project_paths`, the latest first). A double-click or Enter opens one (`project_chosen`); a project whose file
is gone is in italics and does not open. Its right-click menu: Open; Show in Finder / File Explorer
(`file_reveal.py`; a project that is gone: its folder); Browse… for a file that is gone (`reconnect_requested`); Use a
backup ▸ the copies the Easy Saga project keeps of it, newest first (`restore_requested`; the owner gives
`find_backups`); Remove from the list (`project_forgotten`). A row is dragged as its file (a file URL, as Finder
drags it): dropped on the Ongoing tab it opens there (the tab's `FileDrop`), on Finder or Reaper too. The list is hidden
while it is empty.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDateTime, QLocale, QUrl, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QMenu, QMessageBox, QVBoxLayout, QWidget

from easy_saga.core.episode.montage.reaper_backups import ProjectBackup
from easy_saga.ui.common.file_reveal import get_reveal_action_text, reveal_in_file_manager
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.common.theme.style_state import set_text_role

FILE_URLS_MIME_TYPE = "text/uri-list"  # files dragged as Finder drags them
_SHOWN_ROW_COUNT = 4  # the list's height, in rows (with its header): the tracks' list below gets the rest
_ROW_HEIGHT_IN_LINES = 2  # a row with its padding, in lines of text


@dataclass(frozen=True)
class _ProjectRow:
    path: Path
    modified_seconds: float | None  # None: the file is gone


class GeneratedProjectsList(QWidget):
    """The section title and the table of the episode's generated Reaper projects."""

    project_chosen = Signal(object)  # Path of an existing project
    project_forgotten = Signal(object)  # Path to remove from the list
    reconnect_requested = Signal(object)  # Path of a project that is gone: where is it now?
    restore_requested = Signal(object, object)  # (Path of the project, the ProjectBackup to restore there)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title_label = QLabel()
        set_text_role(self.title_label, "section")
        self.projects_table = DataTable(self._build_columns(), row_key=lambda row: row.path)
        self.projects_table.row_activated.connect(self._on_row_activated)
        self.projects_table.add_row_actions = self._add_project_actions
        # Dragged as a file (as from Finder): dropped on the Ongoing tab it opens there; on Finder or Reaper too.
        self.projects_table.enable_row_drag(FILE_URLS_MIME_TYPE, _encode_project_urls)
        self.find_backups: Callable[[Path], list[ProjectBackup]] = lambda _project_path: []
        row_height = self.fontMetrics().height() * _ROW_HEIGHT_IN_LINES
        self.projects_table.setMaximumHeight(row_height * (_SHOWN_ROW_COUNT + 1))
        list_layout = QVBoxLayout(self)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.addWidget(self.title_label)
        list_layout.addWidget(self.projects_table)
        self.setVisible(False)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_project_paths(self, project_paths: tuple[str, ...]) -> None:
        """The projects to list, the latest first (each file's date read now); hidden when there is none."""
        self.projects_table.set_rows([_read_project_row(Path(project_path)) for project_path in project_paths])
        self.setVisible(bool(project_paths))

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Generated Reaper projects (double-click or drag to open)"))
        self.projects_table.setAccessibleName(self.tr("Generated Reaper projects"))

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(
                title=lambda: self.tr("Project"),
                text=lambda row: row.path.name,
                tooltip=self._describe_row,
                is_italic=lambda row: row.modified_seconds is None,
            ),
            TableColumn(
                title=lambda: self.tr("Folder"), text=lambda row: str(row.path.parent), tooltip=self._describe_row
            ),
            TableColumn(
                title=lambda: self.tr("Written"),
                text=self._format_date,
                sort_value=lambda row: row.modified_seconds or 0.0,
            ),
        ]

    def _describe_row(self, row: _ProjectRow) -> str:
        return str(row.path) if row.modified_seconds is not None else self.tr("File not found: {0}").format(row.path)

    def _format_date(self, row: _ProjectRow) -> str:
        if row.modified_seconds is None:
            return self.tr("File not found")
        return _format_moment(datetime.fromtimestamp(row.modified_seconds))

    def _add_project_actions(self, row_menu: QMenu, row: _ProjectRow) -> None:
        """Open; Browse… when the file is gone; Use a backup ▸ its copies; Remove from the list."""
        is_missing = row.modified_seconds is None
        open_action = QAction(self.tr("Open"), row_menu)
        open_action.setEnabled(not is_missing)
        open_action.triggered.connect(lambda: self.project_chosen.emit(row.path))
        row_menu.addAction(open_action)
        row_menu.addAction(self._build_reveal_action(row_menu, row.path))
        if is_missing:
            browse_action = QAction(self.tr("Browse…"), row_menu)
            browse_action.setToolTip(self.tr("Show where the project is now"))
            browse_action.triggered.connect(lambda: self.reconnect_requested.emit(row.path))
            row_menu.addAction(browse_action)
        row_menu.addMenu(self._build_backups_menu(row_menu, row.path))
        forget_action = QAction(self.tr("Remove from the list"), row_menu)
        forget_action.triggered.connect(lambda: self.project_forgotten.emit(row.path))
        row_menu.addAction(forget_action)

    def _build_reveal_action(self, row_menu: QMenu, project_path: Path) -> QAction:
        """Show in Finder (File Explorer…): the project selected; a project that is gone: its folder, if still there."""
        shown_path = project_path if project_path.exists() else project_path.parent
        reveal_action = QAction(get_reveal_action_text(), row_menu)
        reveal_action.setEnabled(shown_path.exists())
        reveal_action.triggered.connect(lambda: self._reveal(shown_path))
        return reveal_action

    def _reveal(self, shown_path: Path) -> None:
        if not reveal_in_file_manager(shown_path):
            QMessageBox.warning(self, get_reveal_action_text(), self.tr("{0} could not be shown.").format(shown_path))

    def _build_backups_menu(self, row_menu: QMenu, project_path: Path) -> QMenu:
        """Use a backup ▸ one entry per copy the Easy Saga project keeps of the project, newest first."""
        backups_menu = QMenu(self.tr("Use a backup"), row_menu)
        backups = self.find_backups(project_path)
        for backup in backups:
            backup_action = backups_menu.addAction(_format_moment(backup.moment))
            backup_action.setToolTip(str(backup.path))
            backup_action.triggered.connect(
                lambda _checked=False, backup=backup: self.restore_requested.emit(project_path, backup)
            )
        if not backups:
            backups_menu.addAction(self.tr("No backup")).setEnabled(False)
        return backups_menu

    def _on_row_activated(self, row: _ProjectRow) -> None:
        if row.modified_seconds is not None:  # a file that is gone does not open
            self.project_chosen.emit(row.path)


def _format_moment(moment: datetime) -> str:
    """A date and time as the user's language writes them, short."""
    return QLocale().toString(QDateTime(moment), QLocale.FormatType.ShortFormat)


def _encode_project_urls(rows: list[_ProjectRow]) -> bytes:
    """The dragged projects as file URLs, one per line; a project whose file is gone carries nothing (refused)."""
    return b"".join(
        bytes(QUrl.fromLocalFile(str(row.path)).toEncoded()) + b"\r\n"
        for row in rows
        if row.modified_seconds is not None
    )


def _read_project_row(project_path: Path) -> _ProjectRow:
    try:
        return _ProjectRow(project_path, project_path.stat().st_mtime)
    except OSError:
        return _ProjectRow(project_path, None)
