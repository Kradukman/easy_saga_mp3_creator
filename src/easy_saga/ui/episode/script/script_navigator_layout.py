"""Whether the navigator (scenes and characters) is shown next to the script, and how wide.

`ScriptNavigatorLayout` drives the ☰ button and the splitter: the choice and the width are remembered
between sessions and shared by the episodes (QSettings). `visibility_changed` asks the tab to show or hide it.
"""

from PySide6.QtCore import QObject, QSettings, QSignalBlocker, Signal
from PySide6.QtWidgets import QSplitter, QToolButton

_NAVIGATOR_VISIBLE_SETTING = "script/navigator_visible"
_SPLITTER_STATE_SETTING = "script/splitter_state"
_DEFAULT_SPLITTER_SIZES = [220, 880]


class ScriptNavigatorLayout(QObject):
    """The user's show/hide choice (☰) and the navigator width (splitter)."""

    visibility_changed = Signal()  # the ☰ choice changed

    def __init__(self, navigator_button: QToolButton, navigator_splitter: QSplitter) -> None:
        super().__init__(navigator_button)
        self._navigator_button = navigator_button
        self._navigator_splitter = navigator_splitter
        saved_splitter_state = QSettings().value(_SPLITTER_STATE_SETTING)
        if saved_splitter_state is None or not navigator_splitter.restoreState(saved_splitter_state):
            navigator_splitter.setSizes(_DEFAULT_SPLITTER_SIZES)
        with QSignalBlocker(navigator_button):  # the page is still being built: shown at the end
            navigator_button.setChecked(_read_saved_choice())
        navigator_button.toggled.connect(self._on_toggled)
        navigator_splitter.splitterMoved.connect(self._save_width)

    def set_shown(self, is_shown: bool) -> None:
        """Show or hide the navigator (through the ☰ button, which remembers the choice)."""
        self._navigator_button.setChecked(is_shown)

    def is_shown(self) -> bool:
        """The user's choice; the navigator itself only shows on the Script tab."""
        return self._navigator_button.isChecked()

    def follow_saved_choice(self) -> None:
        """The choice may have been made in another episode."""
        self.set_shown(_read_saved_choice())

    def _on_toggled(self, is_shown: bool) -> None:
        QSettings().setValue(_NAVIGATOR_VISIBLE_SETTING, is_shown)
        self.visibility_changed.emit()

    def _save_width(self) -> None:
        """Remember the navigator width chosen by dragging the splitter."""
        QSettings().setValue(_SPLITTER_STATE_SETTING, self._navigator_splitter.saveState())


def _read_saved_choice() -> bool:
    return QSettings().value(_NAVIGATOR_VISIBLE_SETTING, True, type=bool)
