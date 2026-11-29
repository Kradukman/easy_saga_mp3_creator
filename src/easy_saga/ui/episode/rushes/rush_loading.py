"""Bring audio files into the Rushes tab: the drop, the file dialog, the reading in the background.

Files dropped or chosen are only passed on (`rush_files_chosen`): the tab decides which ones are new. Each file is
then read off the GUI thread (header and waveform peaks); several can be read at once, each followed by its path.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, QStandardPaths, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from easy_saga.audio.audio_file_info import AudioFileInfo, read_audio_file_info
from easy_saga.audio.audio_formats import SUPPORTED_AUDIO_EXTENSIONS
from easy_saga.audio.waveform_peaks import ProgressCallback, WaveformPeaks
from easy_saga.audio.waveform_peaks_cache import get_waveform_peaks
from easy_saga.ui.common.audio_file_drop import get_dropped_audio_paths
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals
from easy_saga.ui.common.theme.style_state import set_style_state

_WAVEFORM_CACHE_FOLDER_NAME = "waveforms"

LAST_RUSH_FOLDER_SETTING = "rushes/last_folder"


class RushLoading(QObject):
    """Reads rushes in the background; watches the drops on the tab (audio files, all in a supported format)."""

    rush_files_chosen = Signal(list)  # list[Path]: audio files dropped or chosen with the dialog
    loading_progressed = Signal(object, int)  # (Path, percent read)
    rush_loaded = Signal(object, object)  # (AudioFileInfo, WaveformPeaks); AudioFileInfo.file_path is the read path
    load_failed = Signal(object)  # Path that could not be read (the user was told)

    def __init__(self, drop_target: QWidget) -> None:
        super().__init__(drop_target)
        self._drop_target = drop_target
        self._pending_paths: set[Path] = set()
        # Kept until the read ends: the progress of a read reaches the GUI thread through them.
        self._progress_signals: dict[Path, ProgressSignals] = {}
        self._watched_widgets: list[QWidget] = [drop_target]
        drop_target.setAcceptDrops(True)
        drop_target.installEventFilter(self)

    def watch_drops_on(self, child_widget: QWidget) -> None:
        """Audio files dropped on this widget too (e.g. a waveform's viewport, which takes drag events first)."""
        child_widget.setAcceptDrops(True)
        child_widget.installEventFilter(self)
        self._watched_widgets.append(child_widget)

    def stop_watching(self, child_widget: QWidget) -> None:
        """The widget is going away (its rush was removed)."""
        child_widget.removeEventFilter(self)
        if child_widget in self._watched_widgets:
            self._watched_widgets.remove(child_widget)

    def is_loading(self, rush_path: Path) -> bool:
        return rush_path in self._pending_paths

    def forget(self, rush_path: Path) -> None:
        """The rush was removed while being read: its result will be ignored."""
        self._pending_paths.discard(rush_path)

    def choose_rush_files(self) -> None:
        """Ask the user for audio files with a file dialog; they are passed on (`rush_files_chosen`)."""
        extensions_pattern = " ".join(f"*.{extension}" for extension in SUPPORTED_AUDIO_EXTENSIONS)
        chosen_paths, _selected_filter = QFileDialog.getOpenFileNames(
            self._drop_target,
            self.tr("Open rushes"),
            QSettings().value(LAST_RUSH_FOLDER_SETTING, ""),
            self.tr("Audio files ({0})").format(extensions_pattern),
        )
        if chosen_paths:
            self.rush_files_chosen.emit([Path(chosen_path) for chosen_path in chosen_paths])

    def open_rush_file(self, rush_path: Path) -> None:
        """Read `rush_path` in the background; `rush_loaded` when ready, `load_failed` if it cannot be read."""
        QSettings().setValue(LAST_RUSH_FOLDER_SETTING, str(rush_path.parent))
        self._pending_paths.add(rush_path)
        progress_signals = ProgressSignals()
        progress_signals.progress_changed.connect(partial(self._on_progress, rush_path))
        self._progress_signals[rush_path] = progress_signals
        load_task = BackgroundTask(
            _read_rush_file, rush_path, get_waveform_cache_folder(), progress_signals.progress_changed.emit
        )
        load_task.signals.succeeded.connect(partial(self._on_loaded, rush_path))
        load_task.signals.failed.connect(partial(self._on_load_failed, rush_path))
        load_task.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched in self._watched_widgets:
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                return self._on_drag_entered(event)
            if event.type() == QEvent.Type.DragLeave:
                set_style_state(self._drop_target, "dropTarget", False)
            elif event.type() == QEvent.Type.Drop:
                return self._on_dropped(event)
        return super().eventFilter(watched, event)

    def _on_drag_entered(self, event: QDragEnterEvent) -> bool:
        if not get_dropped_audio_paths(event):
            event.ignore()
            return True
        set_style_state(self._drop_target, "dropTarget", True)
        event.acceptProposedAction()
        return True

    def _on_dropped(self, event: QDropEvent) -> bool:
        set_style_state(self._drop_target, "dropTarget", False)
        dropped_rush_paths = get_dropped_audio_paths(event)
        if dropped_rush_paths:
            event.acceptProposedAction()
            self.rush_files_chosen.emit(dropped_rush_paths)
        return True

    def _on_progress(self, rush_path: Path, frames_read: int, total_frames: int) -> None:
        if rush_path in self._pending_paths and total_frames > 0:
            self.loading_progressed.emit(rush_path, round(100 * frames_read / total_frames))

    def _end_reading(self, rush_path: Path) -> bool:
        """Forget the read of `rush_path`; False if the rush was removed meanwhile (its result is ignored)."""
        self._progress_signals.pop(rush_path, None)
        if rush_path not in self._pending_paths:
            return False
        self._pending_paths.discard(rush_path)
        return True

    def _on_loaded(self, rush_path: Path, rush_content: tuple[AudioFileInfo, WaveformPeaks]) -> None:
        if self._end_reading(rush_path):
            self.rush_loaded.emit(*rush_content)

    def _on_load_failed(self, rush_path: Path, error_message: str) -> None:
        """Tell the user why the file could not be read."""
        if not self._end_reading(rush_path):
            return
        self.load_failed.emit(rush_path)
        QMessageBox.warning(
            self._drop_target,
            self.tr("Cannot open rush"),
            self.tr("{0} could not be read:\n{1}").format(rush_path.name, error_message),
        )


def get_waveform_cache_folder() -> Path:
    """Where the rushes' waveforms are saved once computed (this computer's cache folder)."""
    cache_folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    return Path(cache_folder) / _WAVEFORM_CACHE_FOLDER_NAME


def _read_rush_file(
    rush_path: Path, cache_folder: Path, report_progress: ProgressCallback
) -> tuple[AudioFileInfo, WaveformPeaks]:
    """The header and the waveform peaks of an audio file (run in the background): the peaks saved at an earlier
    reading when the file did not change, so a project opens without decoding its rushes again."""
    return read_audio_file_info(rush_path), get_waveform_peaks(rush_path, cache_folder, report_progress)
