"""The theme in use: apply it to the whole app (style, palette, stylesheet) and give its tokens to widgets.

The theme (Studio, Classic, the user's) and the appearance (System / Light / Dark, `color_theme.py`) are two
settings: the appearance picks the light or dark tokens of the theme. With "System", the app follows the OS
live. Widgets that paint colors themselves read `current_tokens()` when their palette changes.
Until the user chooses a theme, the app follows the system's contrast preference (macOS Increase contrast, Windows
contrast themes): Accessible when it asks for more contrast, else Studio (`read_chosen_theme_id`), live.
"""

import sys
from dataclasses import dataclass

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from easy_saga.ui.common.color_theme import (
    COLOR_THEME_SETTING,
    DEFAULT_COLOR_THEME,
    apply_color_theme,
)
from easy_saga.ui.common.theme.theme_stylesheet import build_palette, build_stylesheet
from easy_saga.ui.common.theme.theme_tokens import (
    DEFAULT_THEME_ID,
    ThemeDefinition,
    ThemeTokens,
    load_themes,
    tokens_from_palette,
    with_accent,
)

THEME_SETTING = "appearance/theme"
ACCESSIBLE_THEME_ID = "accessible"
ACCENT_COLOR_SETTING = "appearance/accent_color"  # "" or missing: the theme's own accent
_CUSTOM_STYLE_NAME = "Fusion"  # the one Qt style that follows a stylesheet and a palette everywhere


@dataclass
class _ActiveTheme:
    theme: ThemeDefinition
    appearance: str  # "system", "light" or "dark"
    accent_color: str
    tokens: ThemeTokens


_active_theme: _ActiveTheme | None = None
_themes: dict[str, ThemeDefinition] = {}
_native_style_name = ""
_app_point_size = 0.0


def available_themes() -> dict[str, ThemeDefinition]:
    """Every theme by id, read once (and again by `reload_themes`)."""
    if not _themes:
        _themes.update(load_themes())
    return _themes


def reload_themes() -> dict[str, ThemeDefinition]:
    """Read the theme files again (the user added or edited one), then re-apply the current choice."""
    _themes.clear()
    available_themes()
    if _active_theme is not None:
        apply_theme(_active_theme.theme.theme_id, _active_theme.appearance, _active_theme.accent_color)
    return _themes


def apply_saved_theme(app: QApplication) -> None:
    """At startup: the saved theme, appearance and accent; then follow the OS when the appearance is System."""
    global _native_style_name
    is_mac = sys.platform == "darwin"
    _native_style_name = (app.style().name() or app.style().objectName()) if is_mac else _CUSTOM_STYLE_NAME
    settings = QSettings()
    apply_theme(
        read_chosen_theme_id(),
        settings.value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME),
        settings.value(ACCENT_COLOR_SETTING, ""),
    )
    style_hints = QGuiApplication.styleHints()
    style_hints.colorSchemeChanged.connect(_on_system_color_scheme_changed)
    style_hints.accessibility().contrastPreferenceChanged.connect(_on_system_contrast_changed)


def read_chosen_theme_id() -> str:
    """The theme the user chose, else the one the system's contrast preference asks for."""
    saved_theme_id = QSettings().value(THEME_SETTING, "")
    if saved_theme_id:
        return saved_theme_id
    return ACCESSIBLE_THEME_ID if prefers_more_contrast() else DEFAULT_THEME_ID


def prefers_more_contrast() -> bool:
    """True when the system asks for more contrast."""
    style_hints = QGuiApplication.styleHints()
    return style_hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast


def apply_theme(theme_id: str, appearance: str, accent_color: str = "") -> None:
    """Switch the whole app to this theme and appearance, live (an unknown theme falls back to Studio)."""
    global _active_theme
    themes = available_themes()
    theme = themes.get(theme_id) or themes[DEFAULT_THEME_ID]
    apply_color_theme(appearance)
    app = QApplication.instance()
    is_dark = _is_dark_appearance(appearance)
    # Set before the palette: widgets read current_tokens() while Qt sends them the palette change.
    theme_tokens = _with_chosen_accent(theme.tokens(is_dark), accent_color)
    _active_theme = _ActiveTheme(theme, appearance, accent_color, theme_tokens)
    if theme.native_style:
        app.setStyle(_native_style_name or _CUSTOM_STYLE_NAME)
        app.setPalette(QPalette())  # no role set: Qt uses the OS palette again
        native_tokens = tokens_from_palette(app.palette(), theme.tokens(is_dark))
        _active_theme.tokens = _with_chosen_accent(native_tokens, accent_color)
    else:
        app.setStyle(_CUSTOM_STYLE_NAME)
        app.setPalette(build_palette(_active_theme.tokens))
    app.setStyleSheet(build_stylesheet(theme, _active_theme.tokens, is_dark, _base_point_size(app)))


def current_tokens() -> ThemeTokens:
    """The colors of the theme in use (Studio light before any theme is applied, as in tests)."""
    if _active_theme is None:
        return available_themes()[DEFAULT_THEME_ID].light
    return _active_theme.tokens


def get_theme_tokens(is_dark: bool) -> ThemeTokens:
    """The light or dark colors of the theme in use (Studio before any theme is applied), for content drawn by the
    widget's own light or dark mode (the line types' colors)."""
    return current_theme().tokens(is_dark)


def current_theme() -> ThemeDefinition:
    """The theme in use, with its options (Studio before any theme is applied)."""
    return _active_theme.theme if _active_theme is not None else available_themes()[DEFAULT_THEME_ID]


def current_theme_id() -> str:
    """The theme in use (the default one before any is applied)."""
    return _active_theme.theme.theme_id if _active_theme is not None else DEFAULT_THEME_ID


def _base_point_size(app: QApplication) -> float:
    """The app font's size before any theme scaled the text (read once: the stylesheet never changes it)."""
    global _app_point_size
    if not _app_point_size:
        _app_point_size = app.font().pointSizeF()
    return _app_point_size


def _with_chosen_accent(tokens: ThemeTokens, accent_color: str) -> ThemeTokens:
    return with_accent(tokens, accent_color) if accent_color else tokens


def _is_dark_appearance(appearance: str) -> bool:
    if appearance in ("light", "dark"):
        return appearance == "dark"
    color_scheme = getattr(QGuiApplication.styleHints(), "colorScheme", lambda: Qt.ColorScheme.Unknown)()
    return color_scheme == Qt.ColorScheme.Dark


def _on_system_contrast_changed(_contrast_preference: Qt.ContrastPreference) -> None:
    """The system asks for more (or less) contrast: followed while the user has not chosen a theme."""
    if _active_theme is not None and not QSettings().value(THEME_SETTING, ""):
        apply_theme(read_chosen_theme_id(), _active_theme.appearance, _active_theme.accent_color)


def _on_system_color_scheme_changed(_color_scheme: Qt.ColorScheme) -> None:
    """The OS switched light/dark: with the System appearance, take the theme's other token set."""
    if _active_theme is not None and _active_theme.appearance not in ("light", "dark"):
        apply_theme(_active_theme.theme.theme_id, _active_theme.appearance, _active_theme.accent_color)
