"""The window's appearance: choosing a theme or light / dark in the settings and the View menu, the themes folder."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING
from easy_saga.ui.common.theme import active_theme
from easy_saga.ui.common.theme.theme_tokens import (
    user_themes_folder,
)
from easy_saga.ui.main_window import MainWindow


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
    assert Path(opened_urls[0].toLocalFile()) == user_themes_folder()


def test_dark_menu_action_applies_and_saves_the_theme(qtbot, recording_style_hints):
    main_window = MainWindow(LanguageManager())
    qtbot.addWidget(main_window)

    main_window.menus.color_theme_actions["dark"].trigger()

    assert main_window.menus.color_theme_actions["dark"].isChecked()
    assert not main_window.menus.color_theme_actions["system"].isChecked()
    assert QSettings().value(COLOR_THEME_SETTING) == "dark"
    assert recording_style_hints.requested_color_scheme == Qt.ColorScheme.Dark
