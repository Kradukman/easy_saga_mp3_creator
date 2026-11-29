"""A splitter that keeps the sizes the user dragged it to, between sessions and episodes (one setting per place)."""

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QSplitter


def remember_splitter_sizes(splitter: QSplitter, setting_key: str, default_sizes: list[int]) -> None:
    """Restore the saved sizes (else `default_sizes`), then save them at each drag."""
    saved_state = QSettings().value(setting_key)
    if saved_state is None or not splitter.restoreState(saved_state):
        splitter.setSizes(default_sizes)
    splitter.splitterMoved.connect(lambda _position, _index: QSettings().setValue(setting_key, splitter.saveState()))
