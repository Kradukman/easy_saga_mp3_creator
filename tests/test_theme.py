"""Themes: the built-in ones load and are readable, a user theme adds or completes one, and the app applies them."""

import json

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QLabel

from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.theme import active_theme
from easy_saga.ui.common.theme.style_state import set_style_state
from easy_saga.ui.common.theme.theme_tokens import (
    BUILT_IN_THEMES_FOLDER,
    contrast_ratio,
    load_themes,
    user_themes_folder,
)
from easy_saga.ui.main_window import MainWindow

BUILT_IN_THEME_IDS = sorted(theme_path.stem for theme_path in BUILT_IN_THEMES_FOLDER.glob("*.json"))
_MINIMUM_TEXT_CONTRAST = 4.5  # WCAG AA for body text


@pytest.fixture(autouse=True)
def fresh_theme_list():
    """Each test reads the theme files again (a test may add a user theme)."""
    active_theme._themes.clear()
    yield
    active_theme._themes.clear()


def _write_user_theme(file_name: str, theme_text: str) -> None:
    user_themes_folder().mkdir(parents=True, exist_ok=True)
    (user_themes_folder() / file_name).write_text(theme_text, encoding="utf-8")


def test_studio_and_classic_are_built_in():
    assert {"studio", "classic"} <= set(load_themes())


@pytest.mark.parametrize("theme_id", BUILT_IN_THEME_IDS)
@pytest.mark.parametrize("is_dark", [False, True])
def test_built_in_themes_have_readable_text(theme_id, is_dark):
    tokens = load_themes()[theme_id].tokens(is_dark)
    if load_themes()[theme_id].native_style:
        pytest.skip("a native-style theme takes its text colors from the OS")

    for text_token, background_token in (("text", "window"), ("text", "surface"), ("accent_text", "accent")):
        contrast = contrast_ratio(tokens.color(text_token), tokens.color(background_token))
        assert contrast >= _MINIMUM_TEXT_CONTRAST, f"{text_token} on {background_token}: {contrast:.2f}"


@pytest.mark.parametrize("theme_id", BUILT_IN_THEME_IDS)
@pytest.mark.parametrize("is_dark", [False, True])
def test_built_in_themes_have_visible_status_marks(theme_id, is_dark):
    """Red, orange and green marks (saturations, characters to record…) stand out from the lists (3:1, WCAG for
    graphics)."""
    tokens = load_themes()[theme_id].tokens(is_dark)
    for mark_token in ("danger", "warning", "success"):
        contrast = contrast_ratio(tokens.color(mark_token), tokens.color("surface"))
        assert contrast >= 3.0, f"{mark_token} on surface: {contrast:.2f}"


def test_a_user_theme_with_only_an_accent_takes_the_rest_from_studio():
    _write_user_theme("ocean.json", json.dumps({"name": "Ocean", "light": {"accent": "#0077b6"}}))

    themes = load_themes()

    assert themes["ocean"].name == "Ocean"
    assert themes["ocean"].light.accent == "#0077b6"
    assert themes["ocean"].light.window == themes["studio"].light.window
    assert themes["ocean"].dark == themes["studio"].dark


def test_a_broken_user_theme_is_skipped():
    _write_user_theme("broken.json", "{ not json")

    assert "broken" not in load_themes()


def test_a_dark_theme_gives_a_dark_palette_and_a_stylesheet(qapp):
    active_theme.apply_theme("studio", "dark")

    assert qapp.palette().color(QPalette.ColorRole.Window) == QColor(active_theme.current_tokens().window)
    assert active_theme.current_tokens() == load_themes()["studio"].dark
    assert "QTabBar::tab" in qapp.styleSheet()


def test_the_accent_color_replaces_the_theme_accent_with_readable_text(qapp):
    active_theme.apply_theme("studio", "light", "#ffd60a")

    tokens = active_theme.current_tokens()
    assert tokens.accent == "#ffd60a"
    assert contrast_ratio(tokens.color("accent_text"), tokens.color("accent")) >= _MINIMUM_TEXT_CONTRAST
    assert qapp.palette().color(QPalette.ColorRole.Highlight) == QColor("#ffd60a")


def test_the_classic_theme_keeps_the_os_palette(qapp):
    active_theme.apply_theme("studio", "dark")
    active_theme.apply_theme("classic", "light")

    assert qapp.palette().color(QPalette.ColorRole.Window) == QPalette().color(QPalette.ColorRole.Window)
    assert "QTabBar::tab" not in qapp.styleSheet()  # only the base rules: the native look stays


def test_a_style_state_changes_the_widget_property(qtbot):
    label = QLabel()
    qtbot.addWidget(label)

    set_style_state(label, "dropTarget", True)
    assert label.property("dropTarget") is True
    set_style_state(label, "dropTarget", False)
    assert label.property("dropTarget") is False


def test_choosing_a_theme_in_the_settings_applies_saves_and_checks_it_in_the_menu(qtbot):
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)

    window.settings_dialog.theme_chosen.emit("classic")

    assert QSettings().value(active_theme.THEME_SETTING) == "classic"
    assert active_theme.current_theme_id() == "classic"
    assert window.menus.theme_actions["classic"].isChecked()
    assert window.settings_dialog.theme_combo.currentData() == "classic"


def test_the_view_menu_lists_the_themes_and_applies_one(qtbot):
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)

    window.menus.theme_actions["studio"].trigger()

    assert active_theme.current_theme_id() == "studio"
    assert QApplication.instance().styleSheet()


def test_opening_the_themes_folder_adds_an_example_theme(qtbot, monkeypatch):
    opened_urls = []
    monkeypatch.setattr("easy_saga.ui.appearance_controller.QDesktopServices.openUrl", opened_urls.append)
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)

    window.settings_dialog.themes_folder_requested.emit()

    assert (user_themes_folder() / "my_theme.json").exists()
    assert "my_theme" in window.menus.theme_actions
    assert opened_urls[0].toLocalFile() == str(user_themes_folder())
