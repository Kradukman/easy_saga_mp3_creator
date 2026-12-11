"""Bring script files into an episode: the file dialog, the drag and drop, the analysis in the background.

`ScriptLoading` analyzes a file in the background and emits `script_imported` when it is ready, unless a newer
file was asked for meanwhile. Files chosen or dropped are only passed on (`script_files_chosen`): the episode
tabs decide which episode receives them.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QWidget

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.loading.script_loader import SUPPORTED_SCRIPT_EXTENSIONS, is_supported_script_file
from easy_saga.core.project.project_model import EpisodeSource
from easy_saga.core.project.project_storage import build_episode_source
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.file_drop import FileDrop, list_local_dropped_paths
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
        self.drop = FileDrop(drop_target, _get_dropped_script_paths)
        self.drop.files_dropped.connect(self.script_files_chosen)

    def watch_drops_on(self, *text_viewports: QWidget) -> None:
        """Script files dropped on these too (the texts' viewports, which would insert them as text)."""
        for text_viewport in text_viewports:
            self.drop.watch(text_viewport, is_pass_through=True)  # copied lines dropped there go to the text

    def is_loading(self) -> bool:
        """True while a script file is read."""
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
    return list_local_dropped_paths(event, is_supported_script_file)


def _import_script_file(script_path: Path) -> tuple[AnalyzedScript, EpisodeSource]:
    """Analyze a script file and describe where it comes from (run in the background)."""
    return analyze_script(script_path), build_episode_source(script_path)
