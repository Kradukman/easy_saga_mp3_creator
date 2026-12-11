"""A color the user picks, shown as a square button: a click opens the usual color menu (`ColorMenu`: a palette, then
"Other color…"); the color chosen is saved and shown. Where the color is read from and saved to is given.

Used for the montage's colors (`montage_color_buttons.py`).
"""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QToolButton, QWidget

from easy_saga.ui.common.color_choice import ColorMenu
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon


class ColorSwatch(QToolButton):
    """One color shown as a square, read with `read_color` and saved with `save_color` ("#rrggbb")."""

    color_changed = Signal()

    def __init__(
        self, read_color: Callable[[], str], save_color: Callable[[str], None], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._read_color = read_color
        self._save_color = save_color
        self.color_menu = ColorMenu(self)
        self.color_menu.color_chosen.connect(self._on_color_chosen)
        self.setMenu(self.color_menu)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.show_saved_color()

    def show_saved_color(self) -> None:
        """Show the saved color on the swatch, its tooltip and its menu."""
        color = self._read_color()
        self.setIcon(build_color_swatch_icon(color))
        self.setToolTip(color)
        self.setAccessibleDescription(color)  # its name says what it colors (given by the owner)
        self.color_menu.current_color = color  # the system dialog opens on it

    def _on_color_chosen(self, chosen_color: str) -> None:
        self._save_color(chosen_color)
        self.show_saved_color()
        self.color_changed.emit()
