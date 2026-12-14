"""The menu bar of the main window: its menus and actions, their shortcuts and their texts.

`MainMenus` creates the actions (registered in the shortcut registry, so the user can change their shortcuts in
Settings ▸ Shortcuts) and translates them; it connects nothing: the window wires `triggered`.
"""

import sys

from PySide6.QtCore import QObject, QSettings, Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QMainWindow, QMenu

from easy_saga.i18n import LANGUAGES
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING, COLOR_THEMES, DEFAULT_COLOR_THEME
from easy_saga.ui.common.retranslation import follow_changes

# Rename character: F2 is the usual rename key on Windows and Linux; Mac keyboards hide F keys (⌘⇧R).
_RENAME_CHARACTER_SHORTCUT = QKeySequence("Ctrl+Shift+R") if sys.platform == "darwin" else QKeySequence(Qt.Key.Key_F2)


class MainMenus(QObject):
    """File, Go, Language, View, Tools, Help: the actions are attributes (`new_project_action`…)."""

    def __init__(self, window: QMainWindow, shortcut_registry: ShortcutRegistry, current_language: str) -> None:
        super().__init__(window)
        self._window = window
        self._shortcut_registry = shortcut_registry
        self._build_file_menu()
        self._build_go_menu()
        self._build_language_menu(current_language)
        self._build_view_menu()
        self._build_tools_menu()
        self._build_help_menu()
        follow_changes(window, on_language_change=self.retranslate)
        self.retranslate()

    def check_language(self, language_code: str) -> None:
        """Tick the language in the menu."""
        self.language_actions[language_code].setChecked(True)

    def check_color_theme(self, theme_code: str) -> None:
        """Tick the color appearance in the menu."""
        self.color_theme_actions[theme_code].setChecked(True)

    def set_theme_choices(self, theme_names: dict[str, str], current_theme_id: str) -> dict[str, QAction]:
        """List the themes (id -> name) in View ▸ Theme, the current one checked; the caller wires the actions."""
        self.theme_menu.clear()
        theme_group = QActionGroup(self.theme_menu)
        self.theme_actions = {}
        for theme_id, theme_name in theme_names.items():
            theme_action = QAction(theme_name, self.theme_menu, checkable=True)
            theme_action.setChecked(theme_id == current_theme_id)
            theme_group.addAction(theme_action)
            self.theme_menu.addAction(theme_action)
            self.theme_actions[theme_id] = theme_action
        return self.theme_actions

    def _build_file_menu(self) -> None:
        """Project actions, then episode actions."""
        self.file_menu = menu = self._window.menuBar().addMenu("")
        self.new_project_action = self._add_action(menu, "file.new_project")
        self.open_project_action = self._add_action(menu, "file.open_project", QKeySequence.StandardKey.Open)
        self.open_recent_menu = menu.addMenu("")  # filled by ProjectFileActions.fill_recent_menu when shown
        self.save_project_action = self._add_action(menu, "file.save_project", QKeySequence.StandardKey.Save)
        self.save_project_as_action = self._add_action(menu, "file.save_project_as", QKeySequence.StandardKey.SaveAs)
        menu.addSeparator()
        self.new_episode_action = self._add_action(menu, "file.new_episode", QKeySequence.StandardKey.New)
        self.import_script_action = self._add_action(menu, "file.import_script", QKeySequence("Ctrl+I"))
        self.export_fountain_action = self._add_action(menu, "file.export_fountain", QKeySequence("Ctrl+E"))
        self.close_episode_action = self._add_action(menu, "file.close_episode", QKeySequence.StandardKey.Close)
        menu.addSeparator()
        # On macOS, Qt shows it in the app's own menu (Easy Saga ▸ Settings…) instead.
        self.settings_action = self._add_action(menu, "file.settings", _get_settings_shortcut())
        self.settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        self.quit_action = self._add_action(menu, "file.quit", QKeySequence.StandardKey.Quit)

    def _build_go_menu(self) -> None:
        """Pages of the project and tabs of the current episode, also reachable with shortcuts."""
        self.go_menu = menu = self._window.menuBar().addMenu("")
        self.go_characters_action = self._add_action(menu, "go.characters", QKeySequence("Ctrl+1"))
        self.go_actors_action = self._add_action(menu, "go.actors", QKeySequence("Ctrl+2"))
        menu.addSeparator()
        self.go_script_action = self._add_action(menu, "go.script", QKeySequence("Ctrl+3"))
        self.go_rushes_action = self._add_action(menu, "go.rushes", QKeySequence("Ctrl+4"))
        self.go_sound_design_action = self._add_action(menu, "go.sound_design", QKeySequence("Ctrl+5"))
        self.go_montage_action = self._add_action(menu, "go.montage", QKeySequence("Ctrl+6"))
        self.go_finish_action = self._add_action(menu, "go.finish", QKeySequence("Ctrl+7"))
        menu.addSeparator()
        self.go_previous_episode_action = self._add_action(menu, "go.previous_episode", QKeySequence("Ctrl+PgUp"))
        self.go_next_episode_action = self._add_action(menu, "go.next_episode", QKeySequence("Ctrl+PgDown"))

    def _build_language_menu(self, current_language: str) -> None:
        self.language_menu = self._window.menuBar().addMenu("")
        language_group = QActionGroup(self)
        self.language_actions: dict[str, QAction] = {}
        for language_code, language_name in LANGUAGES.items():
            language_action = QAction(language_name, self, checkable=True)
            language_action.setChecked(language_code == current_language)
            language_group.addAction(language_action)
            self.language_menu.addAction(language_action)
            self.language_actions[language_code] = language_action
        self.language_menu.addSeparator()
        self.edit_translations_action = self._add_action(self.language_menu, "language.edit_translations")

    def _build_view_menu(self) -> None:
        self.view_menu = self._window.menuBar().addMenu("")
        self.sound_library_action = self._add_action(self.view_menu, "view.sound_library")
        self.view_menu.addSeparator()
        self.show_menu = self.view_menu.addMenu("")
        # A single key: text fields keep it while the user types, so it acts only outside text editing.
        self.toggle_project_tree_action = self._add_action(
            self.show_menu, "view.toggle_project_tree", QKeySequence("T")
        )
        self.toggle_project_tree_action.setCheckable(True)
        self.toggle_project_tree_action.setChecked(True)
        self.toggle_navigator_action = self._add_action(self.show_menu, "view.toggle_navigator", QKeySequence("C"))
        self.toggle_navigator_action.setCheckable(True)
        self.toggle_scenes_action = self._add_action(self.show_menu, "view.toggle_scenes", QKeySequence("S"))
        self.toggle_scenes_action.setCheckable(True)
        self.customize_tree_action = self._add_action(self.view_menu, "view.customize_tree")
        self.undock_menu = self.view_menu.addMenu("")  # filled by DockingMenu when shown
        self.put_everything_back_action = self._add_action(self.view_menu, "view.put_everything_back")
        self.theme_menu = self.view_menu.addMenu("")
        self.theme_actions: dict[str, QAction] = {}
        self.color_theme_menu = self.view_menu.addMenu("")
        saved_theme_code = QSettings().value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME)
        theme_group = QActionGroup(self)
        self.color_theme_actions: dict[str, QAction] = {}
        for theme_code in COLOR_THEMES:
            theme_action = QAction(self, checkable=True)
            theme_action.setChecked(theme_code == saved_theme_code)
            theme_group.addAction(theme_action)
            self.color_theme_menu.addAction(theme_action)
            self.color_theme_actions[theme_code] = theme_action

    def _build_tools_menu(self) -> None:
        self.tools_menu = self._window.menuBar().addMenu("")
        self.ai_analysis_action = self._add_action(self.tools_menu, "tools.ai_analysis")
        self.rush_analysis_action = self._add_action(self.tools_menu, "tools.rush_analysis")
        self.sound_analysis_action = self._add_action(self.tools_menu, "tools.sound_analysis")
        self.reanalyze_with_ai_action = self._add_action(self.tools_menu, "tools.reanalyze_with_ai")
        self.tools_menu.addSeparator()
        self.rename_character_action = self._add_action(self.tools_menu, "character.rename", _RENAME_CHARACTER_SHORTCUT)
        self.undo_rename_action = self._add_action(self.tools_menu, "character.undo_rename", QKeySequence("Ctrl+Alt+Z"))

    def _build_help_menu(self) -> None:
        self.help_menu = self._window.menuBar().addMenu("")
        self.accessibility_action = self._add_action(self.help_menu, "help.accessibility")

    def _add_action(
        self, menu: QMenu, action_id: str, default_shortcut: QKeySequence | QKeySequence.StandardKey | None = None
    ) -> QAction:
        """A menu action whose shortcut the user can change."""
        menu_action = QAction(self._window)
        menu.addAction(menu_action)
        self._shortcut_registry.register(action_id, menu_action, default_shortcut or QKeySequence())
        return menu_action

    def retranslate(self) -> None:
        texts_by_item = {
            self.file_menu: self.tr("&File"),
            self.new_project_action: self.tr("New &project"),
            self.open_project_action: self.tr("&Open project…"),
            self.open_recent_menu: self.tr("Open &recent"),
            self.save_project_action: self.tr("&Save project"),
            self.save_project_as_action: self.tr("Save project &as…"),
            self.new_episode_action: self.tr("&New episode"),
            self.import_script_action: self.tr("&Import script…"),
            self.export_fountain_action: self.tr("&Export…"),
            self.close_episode_action: self.tr("&Close episode"),
            self.settings_action: self.tr("Settings…"),
            self.quit_action: self.tr("&Quit"),
            self.go_menu: self.tr("&Go"),
            self.go_characters_action: self.tr("Characters"),
            self.go_actors_action: self.tr("Actors"),
            self.go_script_action: self.tr("Script of the episode"),
            self.go_rushes_action: self.tr("Rushes of the episode"),
            self.go_sound_design_action: self.tr("Sound design of the episode"),
            self.go_montage_action: self.tr("Edit and Mix of the episode"),
            self.go_finish_action: self.tr("Finish of the episode"),
            self.go_previous_episode_action: self.tr("Previous episode"),
            self.go_next_episode_action: self.tr("Next episode"),
            self.language_menu: self.tr("&Language"),
            self.edit_translations_action: self.tr("Edit translations…"),
            **self._list_view_texts(),
            self.tools_menu: self.tr("&Tools"),
            self.ai_analysis_action: self.tr("AI analysis…"),
            self.rush_analysis_action: self.tr("Rush analysis…"),
            self.sound_analysis_action: self.tr("Sound analysis…"),
            self.reanalyze_with_ai_action: self.tr("Re-analyze script with AI"),
            self.rename_character_action: self.tr("Rename character…"),
            self.undo_rename_action: self.tr("Undo the rename"),
            self.help_menu: self.tr("&Help"),
            self.accessibility_action: self.tr("Accessibility…"),
        }
        for menu_item, item_text in texts_by_item.items():
            if isinstance(menu_item, QMenu):
                menu_item.setTitle(item_text)
            else:
                menu_item.setText(item_text)

    def _list_view_texts(self) -> dict[QMenu | QAction, str]:
        return {
            self.view_menu: self.tr("&View"),
            self.sound_library_action: self.tr("Sound library…"),
            self.show_menu: self.tr("Show"),
            self.toggle_project_tree_action: self.tr("Project tree"),
            self.toggle_navigator_action: self.tr("Navigator"),
            self.toggle_scenes_action: self.tr("Scenes"),
            self.customize_tree_action: self.tr("Customize tree…"),
            self.undock_menu: self.tr("Undock"),
            self.put_everything_back_action: self.tr("Put everything back"),
            self.theme_menu: self.tr("Theme"),
            self.color_theme_menu: self.tr("Appearance"),
            self.color_theme_actions["system"]: self.tr("System"),
            self.color_theme_actions["light"]: self.tr("Light"),
            self.color_theme_actions["dark"]: self.tr("Dark"),
        }


def _get_settings_shortcut() -> QKeySequence | QKeySequence.StandardKey:
    """The system's Settings key, else Ctrl+, (Windows has none; Ctrl+, is what most apps use there)."""
    if QKeySequence.keyBindings(QKeySequence.StandardKey.Preferences):
        return QKeySequence.StandardKey.Preferences
    return QKeySequence("Ctrl+,")
