"""Audio files dragged onto the app (the Rushes tab, the Sound design tab's recommendations): what a drop brings,
read by a `FileDrop` (`file_drop.py`); and the same files chosen in a file dialog (`ask_audio_files`), the keyboard
way of every audio drop.
"""

from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QFileDialog, QWidget

from easy_saga.audio.audio_formats import SUPPORTED_AUDIO_EXTENSIONS, is_supported_audio_file
from easy_saga.ui.common.file_drop import list_local_dropped_paths


def get_dropped_audio_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The dragged audio files, or [] if any dragged item is not a local file in a supported format."""
    return list_local_dropped_paths(event, is_supported_audio_file)


def ask_audio_files(parent: QWidget, title: str, start_folder: str = "") -> list[Path]:
    """Audio files the user chooses in a file dialog ([] when cancelled)."""
    extensions_pattern = " ".join(f"*.{extension}" for extension in SUPPORTED_AUDIO_EXTENSIONS)
    files_filter = QCoreApplication.translate("AudioFileDrop", "Audio files ({0})").format(extensions_pattern)
    chosen_paths, _selected_filter = QFileDialog.getOpenFileNames(parent, title, start_folder, files_filter)
    return [Path(chosen_path) for chosen_path in chosen_paths]
