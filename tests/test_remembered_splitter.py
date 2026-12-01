"""A splitter that keeps its sizes, also when parts shrink to strips."""

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtWidgets import QSplitter, QWidget

from easy_saga.ui.common.remembered_splitter import (
    remember_splitter_sizes,
    restore_splitter_part,
    shrink_splitter_part,
)

STRIP = QSize(24, 24)


def _build_splitter(qtbot):
    splitter = QSplitter(Qt.Orientation.Horizontal)
    parts = [QWidget(), QWidget()]
    for part in parts:
        splitter.addWidget(part)
    qtbot.addWidget(splitter)
    splitter.resize(600, 200)
    remember_splitter_sizes(splitter, "test/sizes", [200, 400])
    splitter.show()
    qtbot.waitExposed(splitter)
    return splitter, parts


def test_the_sizes_come_back_whatever_the_order(qtbot):
    splitter, (left, right) = _build_splitter(qtbot)
    sizes = splitter.sizes()
    for first_back, second_back in ((left, right), (right, left)):
        shrink_splitter_part(splitter, left, STRIP)
        qtbot.waitUntil(lambda: splitter.sizes()[0] == 24)
        shrink_splitter_part(splitter, right, STRIP)
        assert splitter.maximumWidth() > 10000 and right.maximumWidth() > 10000  # the last strip fills the place
        restore_splitter_part(splitter, first_back)
        restore_splitter_part(splitter, second_back)
        qtbot.waitUntil(lambda: splitter.sizes() == sizes)


def test_sizes_with_a_shrunk_part_are_not_saved(qtbot):
    splitter, (left, _right) = _build_splitter(qtbot)
    shrink_splitter_part(splitter, left, STRIP)
    splitter.splitterMoved.emit(24, 1)
    assert QSettings().value("test/sizes") is None
    restore_splitter_part(splitter, left)
    splitter.splitterMoved.emit(200, 1)
    assert QSettings().value("test/sizes") is not None
