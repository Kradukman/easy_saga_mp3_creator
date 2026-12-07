"""The theme in use: its palette, its stylesheet and the user's accent color."""

from PySide6.QtCore import QSettings, Qt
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


def test_without_a_chosen_theme_the_system_contrast_preference_decides(qapp, monkeypatch):
    QSettings().remove(active_theme.THEME_SETTING)
    monkeypatch.setattr(active_theme, "prefers_more_contrast", lambda: True)
    assert active_theme.read_chosen_theme_id() == active_theme.ACCESSIBLE_THEME_ID

    monkeypatch.setattr(active_theme, "prefers_more_contrast", lambda: False)
    assert active_theme.read_chosen_theme_id() == "studio"


def test_a_chosen_theme_wins_over_the_system_and_is_kept_when_the_system_changes(qapp, monkeypatch):
    monkeypatch.setattr(active_theme, "prefers_more_contrast", lambda: True)
    QSettings().setValue(active_theme.THEME_SETTING, "studio")
    active_theme.apply_theme("studio", "light")

    active_theme._on_system_contrast_changed(Qt.ContrastPreference.HighContrast)

    assert active_theme.read_chosen_theme_id() == "studio"
    assert active_theme.current_theme_id() == "studio"


def test_the_theme_follows_the_system_live_while_none_is_chosen(qapp, monkeypatch):
    QSettings().remove(active_theme.THEME_SETTING)
    active_theme.apply_theme("studio", "light")
    monkeypatch.setattr(active_theme, "prefers_more_contrast", lambda: True)

    active_theme._on_system_contrast_changed(Qt.ContrastPreference.HighContrast)

    assert active_theme.current_theme_id() == active_theme.ACCESSIBLE_THEME_ID
