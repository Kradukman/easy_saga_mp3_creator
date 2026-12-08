"""Long pure-Python work in a separate process: the rushes' linking, the finished episode's alignment.

Run in a thread, such work holds Python's lock and the window freezes in between; a separate Python ("spawn": a fresh
interpreter that imports only what the work needs; forking a Qt app is unsafe) runs it instead. One process for the
whole app, started at the first task and kept for the next ones; tasks run one at a time. Call `run_in_python_process`
from a background task (it waits for the result). The process has its own memory: give it what it needs with the task
(e.g. the configuration).
"""

import multiprocessing
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import Any

_python_process: ProcessPoolExecutor | None = None


def run_in_python_process(task_function: Callable[..., Any], *task_arguments: Any) -> Any:
    """`task_function(*task_arguments)` run in the app's Python process (both must be picklable: a module-level
    function). If the process died (killed, out of memory), the task runs here this time, in a new process next time."""
    try:
        return _get_python_process().submit(task_function, *task_arguments).result()
    except BrokenProcessPool:
        forget_python_process()
        return task_function(*task_arguments)


def forget_python_process() -> None:
    """Stop the process (a new one starts with the next task)."""
    global _python_process
    if _python_process is not None:
        _python_process.shutdown(wait=False, cancel_futures=True)
    _python_process = None


def _get_python_process() -> ProcessPoolExecutor:
    global _python_process
    if _python_process is None:
        _python_process = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"))
    return _python_process
