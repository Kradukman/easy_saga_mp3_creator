"""Drops of files on a widget, watched one way for the whole app (scripts, rushes, sounds, library folders).

`FileDrop(drop_target, read_paths)` watches a target (and the inner widgets that take drag events first, such as a
scroll area's viewport: `watch`); `read_paths(event)` says which paths a drag brings ([]: refused, the cursor says
so). While an accepted drag hovers, the target is outlined ("dropTarget" style state); a drop emits `files_dropped`.
Over a "pass-through" widget (a text view), a drag it refuses goes on to that widget (e.g. copied lines dropped in the
text). `list_local_dropped_paths(event, accepts)` is the usual `read_paths`: every dragged item a local file it
accepts, else nothing.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QWidget

from easy_saga.ui.common.theme.style_state import set_style_state

DroppedPathsReader = Callable[[QDragEnterEvent | QDropEvent], list[Path]]


def list_local_dropped_paths(event: QDragEnterEvent | QDropEvent, accepts: Callable[[Path], bool]) -> list[Path]:
    """The dragged files when every one is a local file `accepts` takes, else []."""
    dragged_urls = event.mimeData().urls()
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dragged_paths = [Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls]
    return dragged_paths if all(accepts(dragged_path) for dragged_path in dragged_paths) else []


class FileDrop(QObject):
    """Watches a widget for dropped files: the paths it accepts, in the order dropped (see the module's docstring)."""

    files_dropped = Signal(list)  # list[Path], in the order dropped

    def __init__(self, drop_target: QWidget, read_paths: DroppedPathsReader) -> None:
        super().__init__(drop_target)
        self._drop_target = drop_target
        self._read_paths = read_paths
        self._watched_widgets: list[QWidget] = []
        self._pass_through_widgets: list[QWidget] = []
        self.watch(drop_target)

    def watch(self, widget: QWidget, is_pass_through: bool = False) -> None:
        """Drops on this widget too (an inner widget taking drag events first); `is_pass_through`: a drag the drop
        refuses goes on to the widget (a text view takes dropped text)."""
        if not is_pass_through:
            widget.setAcceptDrops(True)
        widget.installEventFilter(self)
        self._watched_widgets.append(widget)
        if is_pass_through:
            self._pass_through_widgets.append(widget)

    def stop_watching(self, widget: QWidget) -> None:
        """The widget is going away."""
        widget.removeEventFilter(self)
        if widget in self._watched_widgets:
            self._watched_widgets.remove(widget)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched not in self._watched_widgets:
            return super().eventFilter(watched, event)
        event_type = event.type()
        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            dropped_paths = self._read_paths(event)
            if not dropped_paths and watched in self._pass_through_widgets:
                return False  # not files for us: the widget takes it (e.g. text)
            if event_type == QEvent.Type.Drop:
                set_style_state(self._drop_target, "dropTarget", False)
                if dropped_paths:
                    event.acceptProposedAction()
                    self.files_dropped.emit(dropped_paths)
                return True
            if not dropped_paths:
                event.ignore()
                return True
            set_style_state(self._drop_target, "dropTarget", True)
            event.acceptProposedAction()
            return True
        if event_type == QEvent.Type.DragLeave:
            set_style_state(self._drop_target, "dropTarget", False)
        return super().eventFilter(watched, event)
