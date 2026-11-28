"""Updates run one per event-loop pass (the window stays responsive in between)."""

from PySide6.QtCore import QObject

from easy_saga.ui.common.spread_calls import SpreadCalls


def test_calls_run_one_per_pass_in_order_and_a_new_call_replaces_the_waiting_one(qtbot):
    parent = QObject()
    spread_calls = SpreadCalls(parent)
    calls = []
    spread_calls.add("a", lambda: calls.append("a, first"))
    spread_calls.add("b", lambda: calls.append("b"))
    spread_calls.add("c", lambda: calls.append("c"))
    spread_calls.add("a", lambda: calls.append("a, again"))  # replaces the first one, goes to the end
    spread_calls.discard("c")
    assert calls == []  # nothing runs at once

    assert spread_calls.is_waiting()
    qtbot.waitUntil(lambda: not spread_calls.is_waiting())
    assert calls == ["b", "a, again"]


def test_run_all_runs_the_waiting_calls_now():
    spread_calls = SpreadCalls(None)
    calls = []
    spread_calls.add(1, lambda: calls.append(1))
    spread_calls.add(2, lambda: calls.append(2))
    spread_calls.run_all()
    assert calls == [1, 2] and not spread_calls.is_waiting()
