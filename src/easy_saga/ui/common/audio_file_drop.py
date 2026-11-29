"""Audio files dragged onto the app (the Rushes tab, the Sound design tab's recommendations): what a drop brings,
read by a `FileDrop` (`file_drop.py`)."""

from pathlib import Path

from PySide6.QtGui import QDragEnterEvent, QDropEvent

from easy_saga.audio.audio_formats import is_supported_audio_file
from easy_saga.ui.common.file_drop import list_local_dropped_paths


def get_dropped_audio_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The dragged audio files, or [] if any dragged item is not a local file in a supported format."""
    return list_local_dropped_paths(event, is_supported_audio_file)
