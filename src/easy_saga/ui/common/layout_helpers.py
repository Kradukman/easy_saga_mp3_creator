"""Small helpers for widgets whose rows are rebuilt from data."""

from PySide6.QtWidgets import QLayout


def remove_all_widgets(layout: QLayout) -> None:
    """Delete every widget and spacer of a layout."""
    while layout.count():
        layout_item = layout.takeAt(0)
        if layout_item.widget() is not None:
            # Hidden now: deleteLater() only deletes it at the next event loop pass, and it would show until then.
            layout_item.widget().hide()
            layout_item.widget().deleteLater()
