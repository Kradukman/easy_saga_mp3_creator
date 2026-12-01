"""A splitter that keeps the sizes the user dragged it to, between sessions and episodes (one setting per place).

A part may shrink to a strip for a while (its area is undocked, see `docking/dock_host.py`): the sizes are then not
saved, and they come back with the part.
"""

from weakref import WeakKeyDictionary

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtWidgets import QSplitter, QWidget

_MAXIMUM_SIZE = 16777215  # Qt's "no maximum"
# The sizes before the first part shrank, and the parts shrunk now with the size of their strip.
_full_sizes: WeakKeyDictionary[QSplitter, list[int]] = WeakKeyDictionary()
_shrunk_parts: WeakKeyDictionary[QSplitter, dict[QWidget, QSize]] = WeakKeyDictionary()


def remember_splitter_sizes(splitter: QSplitter, setting_key: str, default_sizes: list[int]) -> None:
    """Restore the saved sizes (else `default_sizes`), then save them at each drag."""
    saved_state = QSettings().value(setting_key)
    if saved_state is None or not splitter.restoreState(saved_state):
        splitter.setSizes(default_sizes)
    splitter.splitterMoved.connect(lambda _position, _index: _save_sizes(splitter, setting_key))


def shrink_splitter_part(splitter: QSplitter, part: QWidget, strip_size: QSize) -> None:
    """The part only takes a strip of this width (or height)."""
    shrunk_parts = _shrunk_parts.setdefault(splitter, {})
    if not shrunk_parts:
        _full_sizes[splitter] = splitter.sizes()
    shrunk_parts[part] = strip_size
    _limit_shrunk_parts(splitter)


def restore_splitter_part(splitter: QSplitter, part: QWidget) -> None:
    """The part has its size again (the other shrunk parts stay strips)."""
    _shrunk_parts[splitter].pop(part)
    part.setMaximumSize(_MAXIMUM_SIZE, _MAXIMUM_SIZE)
    _limit_shrunk_parts(splitter)
    if any(_full_sizes[splitter]):  # else it was not laid out yet
        splitter.setSizes(_full_sizes[splitter])


def _limit_shrunk_parts(splitter: QSplitter) -> None:
    shrunk_parts = _shrunk_parts[splitter]
    are_all_shrunk = len(shrunk_parts) == splitter.count()
    for index, (part, strip_size) in enumerate(shrunk_parts.items()):
        # With only strips, the last one fills the place: the page around the splitter keeps its layout.
        is_filling = are_all_shrunk and index == len(shrunk_parts) - 1
        if splitter.orientation() == Qt.Orientation.Horizontal:
            part.setMaximumWidth(_MAXIMUM_SIZE if is_filling else strip_size.width())
        else:
            part.setMaximumHeight(_MAXIMUM_SIZE if is_filling else strip_size.height())


def _save_sizes(splitter: QSplitter, setting_key: str) -> None:
    if not _shrunk_parts.get(splitter):
        QSettings().setValue(setting_key, splitter.saveState())
