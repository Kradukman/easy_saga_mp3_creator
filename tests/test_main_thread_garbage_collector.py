"""Tests for the garbage collection kept on the GUI thread."""

import gc

from easy_saga.ui.common.main_thread_garbage_collector import MainThreadGarbageCollector, collect_garbage_if_needed


class _Node:
    def __init__(self) -> None:
        self.self_reference = self  # a reference cycle: only the garbage collector frees it


def test_collector_turns_off_automatic_collection_and_collects_on_its_timer(qtbot):
    was_enabled = gc.isenabled()
    try:
        garbage_collector = MainThreadGarbageCollector()
        assert not gc.isenabled()
        for _ in range(gc.get_threshold()[0] + 1):
            _Node()
        collect_garbage_if_needed()
        assert gc.get_count()[0] < gc.get_threshold()[0]
        garbage_collector.deleteLater()
    finally:
        if was_enabled:
            gc.enable()
