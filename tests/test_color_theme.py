"""Tests for the light / dark theme switch.

The headless "offscreen" Qt platform used by the tests ignores color scheme
requests, so we record the requested scheme instead of reading it back from Qt.
"""

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication

from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING, apply_color_theme
from easy_saga.ui.main_window import MainWindow


class RecordingStyleHints:
    """Stand-in for QStyleHints that remembers the last requested color scheme."""

    def __init__(self) -> None:
        self.requested_color_scheme = None

    def setColorScheme(self, color_scheme: Qt.ColorScheme) -> None:
        self.requested_color_scheme = color_scheme


@pytest.fixture
def recording_style_hints(monkeypatch, qapp):
    style_hints = RecordingStyleHints()
    monkeypatch.setattr(QGuiApplication, "styleHints", lambda: style_hints)
    yield style_hints
    QSettings().remove(COLOR_THEME_SETTING)


@pytest.mark.parametrize(
    ("theme_code", "expected_color_scheme"),
    [
        ("dark", Qt.ColorScheme.Dark),
        ("light", Qt.ColorScheme.Light),
        ("system", Qt.ColorScheme.Unknown),
        ("not-a-theme", Qt.ColorScheme.Unknown),
    ],
)
def test_apply_color_theme_requests_qt_color_scheme(
    recording_style_hints, theme_code, expected_color_scheme
):
    apply_color_theme(theme_code)

    assert recording_style_hints.requested_color_scheme == expected_color_scheme


def test_dark_menu_action_applies_and_saves_the_theme(qtbot, recording_style_hints):
    main_window = MainWindow(LanguageManager())
    qtbot.addWidget(main_window)

    main_window.menus.color_theme_actions["dark"].trigger()

    assert main_window.menus.color_theme_actions["dark"].isChecked()
    assert not main_window.menus.color_theme_actions["system"].isChecked()
    assert QSettings().value(COLOR_THEME_SETTING) == "dark"
    assert recording_style_hints.requested_color_scheme == Qt.ColorScheme.Dark
