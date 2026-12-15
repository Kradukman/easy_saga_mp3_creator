"""A background task's result reaches its receiver, never a receiver deleted meanwhile."""

import threading

from PySide6.QtCore import QObject
from shiboken6 import delete

from easy_saga.ui.common.background_task import BackgroundTask


def test_the_result_reaches_a_living_receiver(qtbot):
    receiver = QObject()
    results = []
    task = BackgroundTask(lambda: 42)
    task.deliver_to(receiver, results.append, results.append)

    with qtbot.waitSignal(task.signals.succeeded):
        task.start()

    assert results == [42]


def test_a_result_arriving_after_the_receiver_was_deleted_is_dropped(qtbot):
    receiver = QObject()
    may_finish = threading.Event()
    results = []
    task = BackgroundTask(lambda: may_finish.wait(5) and 42)
    task.deliver_to(receiver, results.append, results.append)
    task.start()

    delete(receiver)  # the panel is closed while the task still runs
    with qtbot.waitSignal(task.signals.succeeded):
        may_finish.set()

    assert results == []
