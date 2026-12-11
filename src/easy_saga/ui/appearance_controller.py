"""The look chosen by the user: theme, appearance (System / Light / Dark) and accent color (a window collaborator).

View ▸ Theme / Appearance and Settings ▸ General both lead here: the choice is applied at once to the whole
app, remembered for the next launch, and both places show it. The themes folder holds the user's own themes.
"""

import json
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from easy_saga.ui.application.settings_dialog import SettingsDialog
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING, DEFAULT_COLOR_THEME
from easy_saga.ui.common.theme.active_theme import (
    ACCENT_COLOR_SETTING,
    THEME_SETTING,
    apply_theme,
    read_chosen_theme_id,
    available_themes,
    current_theme_id,
    reload_themes,
)
from easy_saga.ui.common.theme.theme_tokens import BUILT_IN_THEMES_FOLDER, DEFAULT_THEME_ID, user_themes_folder
from easy_saga.ui.main_menus import MainMenus

_EXAMPLE_THEME_FILE_NAME = "my_theme.json"


class AppearanceController(QObject):
    """Applies, saves and shows the look chosen in the View menu or the settings."""

    def __init__(self, menus: MainMenus, settings_dialog: SettingsDialog) -> None:
        super().__init__(settings_dialog)
        self._menus = menus
        self._settings_dialog = settings_dialog
        for appearance_code, appearance_action in menus.color_theme_actions.items():
            appearance_action.triggered.connect(lambda _checked, code=appearance_code: self.change_appearance(code))
        settings_dialog.color_theme_chosen.connect(self.change_appearance)
        settings_dialog.theme_chosen.connect(self.change_theme)
        settings_dialog.accent_color_chosen.connect(self.change_accent_color)
        settings_dialog.themes_folder_requested.connect(self.open_themes_folder)
        settings_dialog.themes_reload_requested.connect(self.reload_theme_files)
        # The theme may follow the system's contrast preference (none chosen): the lists show the one in use.
        accessibility_hints = QGuiApplication.styleHints().accessibility()
        accessibility_hints.contrastPreferenceChanged.connect(lambda _preference: self._show_theme_choices())
        self._show_theme_choices()

    def show_current_choices(self) -> None:
        """Before the settings open: the saved appearance and look."""
        self._show_theme_choices()

    def change_appearance(self, appearance_code: str) -> None:
        """Use and save the color appearance (light, dark, system); the menu and the settings show it."""
        QSettings().setValue(COLOR_THEME_SETTING, appearance_code)
        self._apply_saved_choices()
        self._menus.check_color_theme(appearance_code)
        self._settings_dialog.color_theme_combo.setCurrentIndex(
            max(self._settings_dialog.color_theme_combo.findData(appearance_code), 0)
        )

    def change_theme(self, theme_id: str) -> None:
        """Use and save the theme; the theme choices show it."""
        QSettings().setValue(THEME_SETTING, theme_id)
        self._apply_saved_choices()
        self._show_theme_choices()

    def change_accent_color(self, accent_color: str) -> None:
        """An empty color goes back to the theme's own accent."""
        QSettings().setValue(ACCENT_COLOR_SETTING, accent_color)
        self._apply_saved_choices()

    def reload_theme_files(self) -> None:
        """Read the theme files again (a theme edited by the user), then show the choices."""
        reload_themes()
        self._show_theme_choices()

    def open_themes_folder(self) -> None:
        """Open the user's themes folder; a first time, put an example theme in it to copy and edit."""
        themes_folder = user_themes_folder()
        themes_folder.mkdir(parents=True, exist_ok=True)
        if not any(themes_folder.glob("*.json")):
            _write_example_theme(themes_folder)
            self.reload_theme_files()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(themes_folder)))

    def _apply_saved_choices(self) -> None:
        settings = QSettings()
        apply_theme(
            read_chosen_theme_id(),
            settings.value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME),
            settings.value(ACCENT_COLOR_SETTING, ""),
        )

    def _show_theme_choices(self) -> None:
        """The theme list in the menu and in the settings, with the current theme and accent."""
        theme_names = {theme_id: theme.name for theme_id, theme in available_themes().items()}
        theme_id = current_theme_id()
        for theme_action_id, theme_action in self._menus.set_theme_choices(theme_names, theme_id).items():
            theme_action.triggered.connect(lambda _checked, chosen_id=theme_action_id: self.change_theme(chosen_id))
        self._settings_dialog.show_look(theme_names, theme_id, QSettings().value(ACCENT_COLOR_SETTING, ""))


def _write_example_theme(themes_folder: Path) -> None:
    """A copy of Studio named "My theme": every token is there to change."""
    studio_path = BUILT_IN_THEMES_FOLDER / f"{DEFAULT_THEME_ID}.json"
    example_data = json.loads(studio_path.read_text(encoding="utf-8"))
    example_data["name"] = "My theme"
    example_text = json.dumps(example_data, indent=2)
    (themes_folder / _EXAMPLE_THEME_FILE_NAME).write_text(example_text, encoding="utf-8")
