"""The queue of background jobs: one at a time, the others waiting, cancellable while waiting or running."""

import threading

from easy_saga.ui.common.background_queue import CancellableTaskQueue
from easy_saga.ui.common.background_task import BackgroundTask


class _RecordingQueue(CancellableTaskQueue):
    """A job returns its payload; a job whose payload is "loop" runs until it is cancelled."""

    def __init__(self) -> None:
        super().__init__()
        self.started_keys = []
        self.results = []
        self.loop_started = threading.Event()

    def build_task(self, key, payload, is_cancelled):
        def run_job():
            if payload == "loop":
                self.loop_started.set()
                while not is_cancelled():
                    threading.Event().wait(0.005)
                raise RuntimeError("cancelled")
            return payload

        return BackgroundTask(run_job)

    def on_started(self, key):
        self.started_keys.append(key)

    def on_succeeded(self, key, payload, result):
        self.results.append((key, result))


def test_jobs_run_one_after_the_other_and_a_job_asked_twice_runs_once(qtbot):
    queue = _RecordingQueue()
    waiting_keys = []
    queue.waiting.connect(waiting_keys.append)
    queue.request("first", 1)
    queue.request("second", 2)
    queue.request("second", 2)
    assert queue.is_busy_with("second") and waiting_keys == ["second"]
    qtbot.waitUntil(lambda: len(queue.results) == 2)
    assert queue.started_keys == ["first", "second"]
    assert queue.results == [("first", 1), ("second", 2)]
    assert not queue.is_busy_with("first")


def test_a_waiting_job_is_taken_out_and_a_running_one_stopped(qtbot):
    queue = _RecordingQueue()
    cancelled_keys = []
    queue.cancelled.connect(cancelled_keys.append)
    queue.request("long", "loop")
    queue.request("next", "done")
    queue.request("later", "never")
    queue.cancel("later")
    assert cancelled_keys == ["later"]
    assert queue.loop_started.wait(5)

    queue.cancel("long")

    qtbot.waitUntil(lambda: queue.results == [("next", "done")])
    assert cancelled_keys == ["later", "long"]  # stopped: cancelled, not failed


def test_a_failing_job_says_why_and_the_next_one_runs(qtbot):
    queue = _RecordingQueue()
    queue.build_task = lambda key, payload, is_cancelled: BackgroundTask(
        lambda: (_ for _ in ()).throw(OSError("disk full")) if key == "bad" else payload
    )
    queue.on_succeeded = lambda key, payload, result: queue.results.append((key, result))
    failures = []
    queue.failed.connect(lambda key, message: failures.append((key, message)))
    queue.request("bad")
    queue.request("good", 7)
    qtbot.waitUntil(lambda: queue.results == [("good", 7)])
    assert failures == [("bad", "disk full")]
