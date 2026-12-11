"""Run a series of GUI updates one per event-loop pass, so the window stays responsive in between.

A change of the script redraws every rush's marks: each takes tens of milliseconds, all of them together
hundreds. Given here, they run one at a time, with the user's keys and clicks handled between two of them.
"""

from collections.abc import Callable, Hashable

from PySide6.QtCore import QObject, QTimer


class SpreadCalls(QObject):
    """Calls waiting their turn, by key: a new call for a key replaces the one still waiting."""

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._waiting_calls: dict[Hashable, Callable[[], None]] = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)  # the next pass of the event loop
        self._timer.timeout.connect(self._run_next)

    def add(self, key: Hashable, call: Callable[[], None]) -> None:
        """Run `call` at its turn (after the ones waiting); a call waiting for this key is dropped."""
        self._waiting_calls.pop(key, None)
        self._waiting_calls[key] = call
        self._timer.start()

    def discard(self, key: Hashable) -> None:
        """Forget the call waiting for this key (e.g. its widget is gone)."""
        self._waiting_calls.pop(key, None)

    def is_waiting(self) -> bool:
        """True while calls wait their turn."""
        return bool(self._waiting_calls)

    def run_all(self) -> None:
        """Run the waiting calls now (tests)."""
        while self._waiting_calls:
            self._run_next()

    def _run_next(self) -> None:
        if not self._waiting_calls:
            return
        call = self._waiting_calls.pop(next(iter(self._waiting_calls)))
        call()
        if self._waiting_calls:
            self._timer.start()
