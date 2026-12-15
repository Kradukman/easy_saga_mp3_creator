"""A queue of background jobs, one at a time for the whole app, the others waiting their turn: the rushes'
speech to text and their voices (each already uses every core: two at once would each go at half speed).

The queue keeps the waiting jobs (a key: the rush's path, and what the job needs), runs the next one in the
background, lets a job be cancelled (taken out of the queue, or stopped while it runs: the job checks
`is_cancelled`), and cancels everything when the app quits. A subclass says how to run a job (`build_task`) and what
to do with its result (`on_succeeded`); the queue says when a job waits, failed or was cancelled.
"""

import threading
from collections.abc import Callable, Hashable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from easy_saga.ui.common.background_task import BackgroundTask

CancelCheck = Callable[[], bool]


class CancellableTaskQueue(QObject):
    """Runs one background job at a time for the whole app, the others waiting their turn; each can be cancelled.
    Subclasses give `build_task` and `on_succeeded`.
    """

    waiting = Signal(object)  # key: queued behind another job
    failed = Signal(object, str)  # (key, error message)
    cancelled = Signal(object)  # key

    def __init__(self) -> None:
        super().__init__()
        self._waiting_jobs: list[tuple[Hashable, object]] = []
        self.running_key: Hashable | None = None
        self._cancel_event = threading.Event()
        self.running_helpers: list[QObject] = []  # kept while a job runs (its progress signals reach the GUI)
        QApplication.instance().aboutToQuit.connect(self.cancel_all)

    def is_busy_with(self, key: Hashable) -> bool:
        """True while the job runs or waits for its turn."""
        return key == self.running_key or any(waiting_key == key for waiting_key, _payload in self._waiting_jobs)

    def request(self, key: Hashable, payload: object = None) -> None:
        """Run this job now, or after the ones before it (nothing when it already runs or waits)."""
        if self.is_busy_with(key):
            return
        self._waiting_jobs.append((key, payload))
        if self.running_key is not None:
            self.waiting.emit(key)
        self._start_next()

    def cancel(self, key: Hashable) -> None:
        """Take the job out of the queue, or stop it while it runs."""
        if any(waiting_key == key for waiting_key, _payload in self._waiting_jobs):
            self._waiting_jobs = [
                (waiting_key, payload) for waiting_key, payload in self._waiting_jobs if waiting_key != key
            ]
            self.cancelled.emit(key)
        elif key == self.running_key:
            self._cancel_event.set()

    def cancel_all(self) -> None:
        """The app quits: empty the queue and stop the running job."""
        self._waiting_jobs.clear()
        self._cancel_event.set()

    # ----- What a queue's jobs do -----------------------------------------------------

    def build_task(self, key: Hashable, payload: object, is_cancelled: CancelCheck) -> BackgroundTask:
        """The background task of a job (not started). Helpers it needs while running go in `running_helpers`."""
        raise NotImplementedError

    def on_started(self, key: Hashable) -> None:
        """A job starts (a queue may say so)."""

    def on_succeeded(self, key: Hashable, payload: object, result: object) -> None:
        """A job's result (the queue then runs the next job)."""
        raise NotImplementedError

    # ----- Inside -----------------------------------------------------------------------

    def _start_next(self) -> None:
        if self.running_key is not None or not self._waiting_jobs:
            return
        key, payload = self._waiting_jobs.pop(0)
        self.running_key = key
        self._cancel_event = threading.Event()
        task = self.build_task(key, payload, self._cancel_event.is_set)
        task.deliver_to(
            self,
            lambda result: self._on_task_succeeded(key, payload, result),
            lambda error_message: self._on_task_failed(key, error_message),
        )
        self.on_started(key)
        task.start()

    def _on_task_succeeded(self, key: Hashable, payload: object, result: object) -> None:
        self._end_running()
        self.on_succeeded(key, payload, result)
        self._start_next()

    def _on_task_failed(self, key: Hashable, error_message: str) -> None:
        was_cancelled = self._cancel_event.is_set()
        self._end_running()
        if was_cancelled:
            self.cancelled.emit(key)
        else:
            self.failed.emit(key, error_message)
        self._start_next()

    def _end_running(self) -> None:
        self.running_key = None
        self.running_helpers = []
