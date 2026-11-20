"""Bring script files into an episode: the file dialog, the drag and drop, the analysis in the background.

`ScriptLoading` analyzes a file in the background and emits `script_imported` when it is ready, unless a newer
file was asked for meanwhile. Files chosen or dropped are only passed on (`script_files_chosen`): the episode
tabs decide which episode receives them.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QWidget

from easy_saga.ui.common.theme.style_state import set_style_state
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.loading.script_loader import SUPPORTED_SCRIPT_EXTENSIONS, is_supported_script_file
from easy_saga.core.project.project_model import EpisodeSource
from easy_saga.core.project.project_storage import build_episode_source
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.episode.script.script_export_actions import LAST_SCRIPT_FOLDER_SETTING


class ScriptLoading(QObject):
    """Loads one script at a time (the latest asked wins); watches the drops on the tab."""

    script_imported = Signal(object, object)  # (AnalyzedScript, EpisodeSource): show it as the episode's script
    load_failed = Signal()  # the file could not be read (the user was told): show the previous state again
    script_files_chosen = Signal(list)  # list[Path]: script files dropped or chosen with the dialog

    def __init__(self, drop_target: QWidget, file_name_label: QLabel) -> None:
        super().__init__(drop_target)
        self._drop_target = drop_target
        self._file_name_label = file_name_label
        self._latest_requested_path: Path | None = None
        self._watched_widgets: list[QWidget] = [drop_target]
        drop_target.setAcceptDrops(True)
        drop_target.installEventFilter(self)

    def watch_drops_on(self, *text_viewports: QWidget) -> None:
        """Script files dropped on these too (the texts' viewports, which would insert them as text)."""
        for text_viewport in text_viewports:
            text_viewport.installEventFilter(self)
            self._watched_widgets.append(text_viewport)

    def is_loading(self) -> bool:
        return self._latest_requested_path is not None

    def forget_loading(self) -> None:
        """Another episode content is shown: a script still loading will not be shown."""
        self._latest_requested_path = None

    def choose_script_files(self) -> None:
        """Ask the user for script files with a file dialog; they are passed on (`script_files_chosen`)."""
        extensions_pattern = " ".join(f"*.{extension}" for extension in SUPPORTED_SCRIPT_EXTENSIONS)
        chosen_paths, _selected_filter = QFileDialog.getOpenFileNames(
            self._drop_target,
            self.tr("Import scripts"),
            QSettings().value(LAST_SCRIPT_FOLDER_SETTING, ""),
            self.tr("Scripts ({0})").format(extensions_pattern),
        )
        if chosen_paths:
            self.script_files_chosen.emit([Path(chosen_path) for chosen_path in chosen_paths])

    def open_script_file(self, script_path: Path) -> None:
        """Analyze `script_path` in the background; `script_imported` when ready."""
        QSettings().setValue(LAST_SCRIPT_FOLDER_SETTING, str(script_path.parent))
        self._latest_requested_path = script_path
        self._file_name_label.setText(self.tr("Loading {0}…").format(script_path.name))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        load_task = BackgroundTask(_import_script_file, script_path)
        load_task.signals.succeeded.connect(partial(self._on_loaded, script_path))
        load_task.signals.failed.connect(partial(self._on_load_failed, script_path))
        load_task.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Drops on the tab or its texts: only local files that are all in a supported format (over a text, any
        other drop, e.g. copied lines, goes on to the text)."""
        if watched in self._watched_widgets:
            is_over_text = watched is not self._drop_target
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if is_over_text and not _get_dropped_script_paths(event):
                    return False
                return self._on_drag_entered(event)
            if event.type() == QEvent.Type.DragLeave:
                set_style_state(self._drop_target, "dropTarget", False)
            elif event.type() == QEvent.Type.Drop:
                if is_over_text and not _get_dropped_script_paths(event):
                    return False
                return self._on_dropped(event)
        return super().eventFilter(watched, event)

    def _on_drag_entered(self, event: QDragEnterEvent) -> bool:
        if not _get_dropped_script_paths(event):
            event.ignore()
            return True
        set_style_state(self._drop_target, "dropTarget", True)
        event.acceptProposedAction()
        return True

    def _on_dropped(self, event: QDropEvent) -> bool:
        set_style_state(self._drop_target, "dropTarget", False)
        dropped_script_paths = _get_dropped_script_paths(event)
        if dropped_script_paths:
            event.acceptProposedAction()
            self.script_files_chosen.emit(dropped_script_paths)
        return True

    def _on_loaded(self, script_path: Path, import_result: tuple[AnalyzedScript, EpisodeSource]) -> None:
        QApplication.restoreOverrideCursor()
        if script_path != self._latest_requested_path:
            return  # a newer file was asked for meanwhile
        self._latest_requested_path = None
        self.script_imported.emit(*import_result)

    def _on_load_failed(self, script_path: Path, error_message: str) -> None:
        """Tell the user why the file could not be read."""
        QApplication.restoreOverrideCursor()
        if script_path != self._latest_requested_path:
            return
        self._latest_requested_path = None
        self.load_failed.emit()
        QMessageBox.warning(
            self._drop_target,
            self.tr("Cannot open script"),
            self.tr("{0} could not be read:\n{1}").format(script_path.name, error_message),
        )


def _get_dropped_script_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The dragged script files, or [] if any dragged item is not a local script file."""
    dragged_urls = event.mimeData().urls()
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dragged_paths = [Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls]
    if not all(is_supported_script_file(dragged_path) for dragged_path in dragged_paths):
        return []
    return dragged_paths


def _import_script_file(script_path: Path) -> tuple[AnalyzedScript, EpisodeSource]:
    """Analyze a script file and describe where it comes from (run in the background)."""
    return analyze_script(script_path), build_episode_source(script_path)
