"""The theme in use: its palette, its stylesheet and the user's accent color."""

from PySide6.QtGui import QColor, QPalette

from easy_saga.ui.common.theme import active_theme
from easy_saga.ui.common.theme.theme_tokens import (
    contrast_ratio,
    load_themes,
)
from theme_contrast import MINIMUM_TEXT_CONTRAST


def test_a_dark_theme_gives_a_dark_palette_and_a_stylesheet(qapp):
    active_theme.apply_theme("studio", "dark")

    assert qapp.palette().color(QPalette.ColorRole.Window) == QColor(active_theme.current_tokens().window)
    assert active_theme.current_tokens() == load_themes()["studio"].dark
    assert "QTabBar::tab" in qapp.styleSheet()


def test_the_accent_color_replaces_the_theme_accent_with_readable_text(qapp):
    active_theme.apply_theme("studio", "light", "#ffd60a")

    tokens = active_theme.current_tokens()
    assert tokens.accent == "#ffd60a"
    assert contrast_ratio(tokens.color("accent_text"), tokens.color("accent")) >= MINIMUM_TEXT_CONTRAST
    assert qapp.palette().color(QPalette.ColorRole.Highlight) == QColor("#ffd60a")


def test_the_classic_theme_keeps_the_os_palette(qapp):
    active_theme.apply_theme("studio", "dark")
    active_theme.apply_theme("classic", "light")

    assert qapp.palette().color(QPalette.ColorRole.Window) == QPalette().color(QPalette.ColorRole.Window)
    assert "QTabBar::tab" not in qapp.styleSheet()  # only the base rules: the native look stays
