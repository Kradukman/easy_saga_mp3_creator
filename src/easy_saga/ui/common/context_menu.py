"""A menu built for one click, shown one way: opened only when it has actions, freed once closed."""

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu


def show_menu(menu: QMenu, global_position: QPoint) -> None:
    """Open `menu` at `global_position` (blocks until it closes), then free it (it was built for this click)."""
    if not menu.isEmpty():
        menu.exec(global_position)
    menu.deleteLater()
