"""Drops on the sound library window: folders, or audio files (their folder is added).

A drop is accepted only when every dragged item is a local folder or an audio file in a supported format; the window
is highlighted while such a drop hovers it, and anything else is refused (the cursor says so).
"""

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QWidget

from easy_saga.audio.audio_formats import is_supported_audio_file
from easy_saga.ui.common.theme.style_state import set_style_state


class LibraryFolderDrop(QObject):
    """Watches the drops on the window and on the lists inside it (their viewports take drag events first)."""

    folders_dropped = Signal(list)  # list[Path]: the folders to add, in the order dropped, each once

    def __init__(self, drop_target: QWidget, inner_widgets: list[QWidget]) -> None:
        super().__init__(drop_target)
        self._drop_target = drop_target
        self._watched_widgets = [drop_target, *inner_widgets]
        for watched_widget in self._watched_widgets:
            watched_widget.setAcceptDrops(True)
            watched_widget.installEventFilter(self)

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
        if not get_dropped_library_folders(event):
            event.ignore()
            return True
        set_style_state(self._drop_target, "dropTarget", True)
        event.acceptProposedAction()
        return True

    def _on_dropped(self, event: QDropEvent) -> bool:
        set_style_state(self._drop_target, "dropTarget", False)
        dropped_folders = get_dropped_library_folders(event)
        if dropped_folders:
            event.acceptProposedAction()
            self.folders_dropped.emit(dropped_folders)
        return True


def get_dropped_library_folders(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The folders to add (an audio file gives its folder), or [] if any dragged item is something else."""
    dragged_urls = event.mimeData().urls()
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
