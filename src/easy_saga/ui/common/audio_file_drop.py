"""Drops of audio files on a widget (the Rushes tab, the Sound design tab's recommendations).

A drop is accepted only when every dragged item is a local audio file in a supported format; the target is outlined
while such a drop hovers it ("dropTarget" style state), and anything else is refused (the cursor says so).
"""

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QWidget

from easy_saga.audio.audio_formats import is_supported_audio_file
from easy_saga.ui.common.theme.style_state import set_style_state


class AudioFileDrop(QObject):
    """Watches the drops on a target and on widgets inside it (a scroll area's viewport takes drag events first)."""

    files_dropped = Signal(list)  # list[Path], in the order dropped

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
                if not get_dropped_audio_paths(event):
                    event.ignore()
                    return True
                set_style_state(self._drop_target, "dropTarget", True)
                event.acceptProposedAction()
                return True
            if event.type() == QEvent.Type.DragLeave:
                set_style_state(self._drop_target, "dropTarget", False)
            elif event.type() == QEvent.Type.Drop:
                set_style_state(self._drop_target, "dropTarget", False)
                dropped_paths = get_dropped_audio_paths(event)
                if dropped_paths:
                    event.acceptProposedAction()
                    self.files_dropped.emit(dropped_paths)
                return True
        return super().eventFilter(watched, event)


def get_dropped_audio_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """The dragged audio files, or [] if any dragged item is not a local file in a supported format."""
    dragged_urls = event.mimeData().urls()
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dragged_paths = [Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls]
    if not all(is_supported_audio_file(dragged_path) for dragged_path in dragged_paths):
        return []
    return dragged_paths
