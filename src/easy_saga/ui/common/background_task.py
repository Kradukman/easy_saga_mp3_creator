"""Run a slow function off the GUI thread and get its result back through Qt signals."""

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from shiboken6 import isValid

# Started tasks are kept here until their result reaches the GUI thread; otherwise
# Python could garbage-collect a task (and its signals) while a worker still runs it.
_running_background_tasks: set["BackgroundTask"] = set()


class BackgroundTaskSignals(QObject):
    """Signals of a BackgroundTask (a QRunnable cannot emit signals itself).

    Signals are delivered on the GUI thread, so connected slots may update widgets.
    """

    succeeded = Signal(object)  # return value of the function
    failed = Signal(str)  # error message, ready to show to the user


class ProgressSignals(QObject):
    """Progress of a background task: pass `progress_changed.emit` to the task as its progress callback.

    Created on the GUI thread, so the progress reaches the connected slots on the GUI thread.
    """

    progress_changed = Signal(int, int)  # done, total


class BackgroundTask(QRunnable):
    """Call `task_function(*task_arguments)` on Qt's global thread pool.

    Usage:
        task = BackgroundTask(load_script, script_path)
        task.signals.succeeded.connect(on_loaded)
        task.signals.failed.connect(on_failed)
        task.start()

    A slot that is a lambda or a partial is not cut when its object is deleted: connect it with
    `deliver_to(receiver, ...)` instead, so a result arriving after the receiver was closed is dropped.
    """

    def __init__(self, task_function: Callable[..., Any], *task_arguments: Any) -> None:
        super().__init__()
        # Python owns the task: Qt must not delete it when run() returns.
        self.setAutoDelete(False)
        self._task_function = task_function
        self._task_arguments = task_arguments
        self.signals = BackgroundTaskSignals()

    def deliver_to(
        self, receiver: QObject, on_succeeded: Callable[[Any], None], on_failed: Callable[[str], None]
    ) -> None:
        """Connect the result and the error to `receiver`'s callbacks, skipped once `receiver` is deleted.

        Qt cuts a connection to a deleted object's own method, not to a lambda calling it: a slow task
        finishing after its panel was closed would otherwise call into the deleted panel.
        """
        self.signals.succeeded.connect(_call_while_alive(receiver, on_succeeded))
        self.signals.failed.connect(_call_while_alive(receiver, on_failed))

    def start(self) -> None:
        """Queue the task on the global thread pool."""
        _running_background_tasks.add(self)
        # Connected last, so it runs after the caller's slots, on the GUI thread.
        self.signals.succeeded.connect(self._forget_finished_task)
        self.signals.failed.connect(self._forget_finished_task)
        QThreadPool.globalInstance().start(self)

    def _forget_finished_task(self, _result_or_error: object) -> None:
        """Release the reference taken in start() once the result was delivered."""
        _running_background_tasks.discard(self)

    def run(self) -> None:
        """Executed on a worker thread: never touch widgets here, only emit signals."""
        try:
            task_result = self._task_function(*self._task_arguments)
        except Exception as error:  # noqa: BLE001 - any failure must reach the UI, not kill the thread
            self.signals.failed.emit(str(error) or type(error).__name__)
            return
        self.signals.succeeded.emit(task_result)


def _call_while_alive(receiver: QObject, callback: Callable[[Any], None]) -> Callable[[Any], None]:
    """`callback`, made to do nothing once `receiver`'s Qt object is deleted."""

    def call_if_alive(value: Any) -> None:
        if isValid(receiver):
            callback(value)

    return call_if_alive
