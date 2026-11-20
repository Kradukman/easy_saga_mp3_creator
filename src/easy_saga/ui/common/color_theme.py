"""Light / dark appearance: follow the OS or force one, using Qt's built-in color schemes.

The "color theme" codes here are the appearance (System / Light / Dark); the theme itself (Studio,
Classic, the user's) is in `theme/active_theme.py`, which picks its light or dark colors from the appearance.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

# Theme code saved in the settings -> Qt color scheme. "Unknown" tells Qt to follow the OS.
COLOR_THEMES = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}
DEFAULT_COLOR_THEME = "system"
COLOR_THEME_SETTING = "appearance/color_theme"


def apply_color_theme(theme_code: str) -> None:
    """Switch the whole app to `theme_code` ("system", "light" or "dark"), live.

    Qt updates the palette of every widget by itself; unknown codes fall back to "system".
    """
    color_scheme = COLOR_THEMES.get(theme_code, COLOR_THEMES[DEFAULT_COLOR_THEME])
    QGuiApplication.styleHints().setColorScheme(color_scheme)


def is_dark_palette(palette: QPalette) -> bool:
    """True when the window background is dark (dark mode)."""
    return palette.color(QPalette.ColorRole.Window).lightness() < 128
