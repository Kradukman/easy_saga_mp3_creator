"""Choose a color with the system color dialog: the one place for it."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QWidget

_DEFAULT_COLOR = "#ffffff"


def ask_color(parent: QWidget, current_color: str, title: str) -> str | None:
    """The chosen color as "#rrggbb", None when cancelled; the dialog opens on `current_color` (white if none)."""
    chosen_color = QColorDialog.getColor(QColor(current_color or _DEFAULT_COLOR), parent, title)
    return chosen_color.name() if chosen_color.isValid() else None
