"""The character highlight colors of the application settings, and their small color squares.

The selection slot colors ("selection 1 is yellow, 2 is green…") are an app preference
(QSettings); they are edited in Settings ▸ Highlight and used by every Script tab.
"""

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QIcon

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.ui.common.color_icons import build_color_icon

SLOT_COLORS_SETTING = "script/highlight_slot_colors"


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
    """Save the colors of the highlight slots."""
    QSettings().setValue(SLOT_COLORS_SETTING, list(slot_colors))


def build_color_swatch_icon(color: str, size: int = 16) -> QIcon:
    """The color square of a highlight color (`color_icons.py`, like every color icon of the app)."""
    return build_color_icon(color, size)
