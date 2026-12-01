"""Drops on the sound library window: folders, or audio files (their folder is added), read by a `FileDrop`
(`ui/common/file_drop.py`). A drop is accepted only when every dragged item is a local folder or an audio file in a
supported format; the library's own sounds (dragged to a sound line and let go here) are refused."""

from pathlib import Path

from PySide6.QtGui import QDragEnterEvent, QDropEvent

from easy_saga.audio.audio_formats import is_supported_audio_file
from easy_saga.ui.application.sound_library.library_sound_drag import are_library_sounds


def get_dropped_library_folders(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The folders to add (an audio file gives its folder), or [] if any dragged item is something else."""
    dragged_urls = event.mimeData().urls()
    if are_library_sounds(event.mimeData()):
        return []
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dropped_folders: list[Path] = []
    for dragged_path in (Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls):
        if dragged_path.is_dir():
            folder_path = dragged_path
        elif is_supported_audio_file(dragged_path):
            folder_path = dragged_path.parent
        else:
            return []
        if folder_path not in dropped_folders:
            dropped_folders.append(folder_path)
    return dropped_folders
