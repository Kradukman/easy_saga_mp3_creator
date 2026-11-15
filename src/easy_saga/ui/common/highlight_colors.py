"""The character highlight colors of the application settings, and their small color squares.

The selection slot colors ("selection 1 is yellow, 2 is green…") are an app preference
(QSettings); they are edited in Settings ▸ Highlight and used by every Script tab.
"""

from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS

SLOT_COLORS_SETTING = "script/highlight_slot_colors"
_SWATCH_BORDER_COLOR = QColor("#666666")


def load_slot_colors() -> list[str]:
    """The saved slot colors ("#rrggbb", slot 1 first), or the 10 defaults when none are saved."""
    saved_colors = QSettings().value(SLOT_COLORS_SETTING)
    if isinstance(saved_colors, str):
        saved_colors = [saved_colors]  # QSettings gives back a one-item list as a plain string
    if not isinstance(saved_colors, list):
        return list(DEFAULT_SLOT_COLORS)
    valid_colors = [str(color) for color in saved_colors if QColor.isValidColorName(str(color))]
    return valid_colors or list(DEFAULT_SLOT_COLORS)


def save_slot_colors(slot_colors: list[str]) -> None:
    QSettings().setValue(SLOT_COLORS_SETTING, list(slot_colors))


def paint_color_swatch(painter: QPainter, swatch_rect: QRect, color: str) -> None:
    """A filled square with a thin border, readable on light and dark backgrounds."""
    painter.save()
    painter.setPen(_SWATCH_BORDER_COLOR)
    painter.setBrush(QColor(color))
    painter.drawRect(swatch_rect.adjusted(0, 0, -1, -1))
    painter.restore()


def build_color_swatch_icon(color: str, size: int = 16) -> QIcon:
    """An icon showing the color square, for buttons and list items.

    The same pixmap is given for the selected state, which some styles would otherwise tint.
    """
    swatch_pixmap = QPixmap(size, size)
    swatch_pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(swatch_pixmap)
    paint_color_swatch(painter, QRect(0, 0, size, size), color)
    painter.end()
    swatch_icon = QIcon(swatch_pixmap)
    swatch_icon.addPixmap(swatch_pixmap, QIcon.Mode.Selected)
    return swatch_icon
