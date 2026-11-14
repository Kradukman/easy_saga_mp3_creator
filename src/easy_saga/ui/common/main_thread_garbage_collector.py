"""Run Python's garbage collector on the GUI thread only.

Python may collect garbage in whatever thread happens to allocate memory. When the
garbage holds Qt widgets (e.g. rows of a rebuilt panel) and the collection runs in a
background task, Qt objects get destroyed outside the GUI thread, which crashes the app.
So the automatic collection is turned off, and a timer runs it on the GUI thread instead.
"""

import gc

from PySide6.QtCore import QObject, QTimer

_CHECK_INTERVAL_MILLISECONDS = 500


class MainThreadGarbageCollector(QObject):
    """Collect garbage regularly from the GUI thread (keep one instance alive for the whole app)."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        gc.disable()
        self._check_timer = QTimer(self)
        self._check_timer.timeout.connect(collect_garbage_if_needed)
        self._check_timer.start(_CHECK_INTERVAL_MILLISECONDS)


def collect_garbage_if_needed() -> None:
    """Collect the generations that reached Python's usual thresholds (cheap when nothing is due)."""
    first_threshold, second_threshold, third_threshold = gc.get_threshold()
    first_count, second_count, third_count = gc.get_count()
    if third_count > third_threshold:
        gc.collect(2)
    elif second_count > second_threshold:
        gc.collect(1)
    elif first_count > first_threshold:
        gc.collect(0)
