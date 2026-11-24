"""Show a non-modal window in front: the user keeps working in the others (settings, analysis dialogs, library)."""

from PySide6.QtWidgets import QWidget


def show_in_front(window: QWidget) -> None:
    """Show the window (or keep it shown), above the others, with the keyboard focus."""
    window.show()
    window.raise_()
    window.activateWindow()
