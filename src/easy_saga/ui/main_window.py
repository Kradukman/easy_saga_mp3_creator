"""Main window: the navigation sidebar on the left, the chosen page on the right.

Three levels, as in `features_txt/00_architecture.txt`:
- the project (sidebar top): its characters across episodes, its actors;
- each episode (sidebar, under "Episodes"): its page with the Script | Rushes | Montage tabs;
- the application (top menu "Application"): sound library, settings (shortcuts, language…).
The File menu works on the project (a folder holding every episode, the characters, the actors
and the layouts): new, open, save. A saved project is also saved automatically after each
change. The last project is reopened at startup.
"""

import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
)

from easy_saga.core.episode.script.analysis.character_cue_parsing import normalize_character_name
from easy_saga.core.project.project_storage import PROJECT_FOLDER_SUFFIX, ProjectFileError, is_project_folder
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout, build_custom_layout
from easy_saga.i18n import LANGUAGES, LanguageManager
from easy_saga.ui.application.ai_analysis_dialog import AiAnalysisDialog
from easy_saga.ui.application.settings_dialog import HIGHLIGHT_TAB_INDEX, SettingsDialog
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.common.color_theme import (
    COLOR_THEME_SETTING,
    COLOR_THEMES,
    DEFAULT_COLOR_THEME,
    apply_color_theme,
)
from easy_saga.ui.common.highlight_colors import save_slot_colors
from easy_saga.ui.common.navigation_element_drag import build_list_key, build_section_key
from easy_saga.ui.episode.episode_page import MONTAGE_TAB_INDEX, RUSHES_TAB_INDEX, SCRIPT_SECTION, SCRIPT_TAB_INDEX
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.episode.script.editor.page_layout_dialog import PageLayoutDialog
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    SCENES_ELEMENT_KEY,
    CHARACTERS_PAGE_KEY,
    EPISODE_LEVEL,
    SCRIPT_LEVEL,
    NavigationLayout,
    Placement,
    build_episode_page_key,
    get_list_view_key,
    get_navigation_element,
    get_section,
    load_navigation_layout,
    parse_episode_page_key,
    save_navigation_layout,
)
from easy_saga.ui.navigation.navigation_layout_dialog import NavigationLayoutDialog
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar
from easy_saga.ui.project.actors.actors_page import ActorsPage
from easy_saga.ui.project.characters.project_characters_tab import ProjectCharactersTab
from easy_saga.ui.project_controller import LAST_PROJECT_FOLDER_SETTING, ProjectController

_STATUS_MESSAGE_MILLISECONDS = 4000
# Rename character: F2 is the usual rename key on Windows and Linux; Mac keyboards hide F keys (⌘⇧R).
_RENAME_CHARACTER_SHORTCUT = QKeySequence("Ctrl+Shift+R") if sys.platform == "darwin" else QKeySequence(Qt.Key.Key_F2)
_SIDEBAR_WIDTH = 220
_DEFAULT_WINDOW_SIZE = (1300, 800)


class MainWindow(QMainWindow):
    def __init__(self, languages: LanguageManager) -> None:
        super().__init__()
        self._languages = languages
        self.resize(*_DEFAULT_WINDOW_SIZE)
        self._shown_characters: tuple = ()
        self._shown_similar_characters: list = []
        self._current_page_key = ""
        self.shortcut_registry = ShortcutRegistry()

        self.sidebar = NavigationSidebar()
        self.episode_pages = EpisodePages()
        self.characters_tab = ProjectCharactersTab()
        self.actors_page = ActorsPage()
        self.pages_stack = QStackedWidget()
        for page in (self.episode_pages, self.characters_tab, self.actors_page):
            self.pages_stack.addWidget(page)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.pages_stack)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([_SIDEBAR_WIDTH, _DEFAULT_WINDOW_SIZE[0] - _SIDEBAR_WIDTH])
        self.setCentralWidget(splitter)
        self.project_controller = ProjectController(self.episode_pages, self.tr("Untitled project"), self)

        # Kept between openings, so a download goes on when the dialog is closed.
        self.ai_analysis_dialog = AiAnalysisDialog(self)
        self._build_menus()
        self.settings_dialog = SettingsDialog(self.shortcut_registry, self)
        self.sound_library_window = self._build_sound_library_window()
        self._connect_signals()
        self.retranslate()
        self.navigation_layout = load_navigation_layout()
        self.navigation_layout_dialog = NavigationLayoutDialog(self)
        self.navigation_layout_dialog.layout_chosen.connect(self.apply_navigation_layout)
        self.episode_pages.set_menu_extenders(self._extend_section_tab_menu, self._extend_list_button_menu)
        self._apply_navigation_layout_to_pages()
        self._refresh_sidebar()
        self.show_page(build_episode_page_key(self.episode_pages.get_current_script_tab().get_episode().episode_id))
        self._reopen_last_project()

    # ----- Pages ----------------------------------------------------------------

    def show_page(self, page_key: str) -> None:
        """Show a page of the sidebar: project characters, actors, an episode or one of its nodes."""
        episode_page_parts = parse_episode_page_key(page_key)
        if page_key == CHARACTERS_PAGE_KEY:
            self.pages_stack.setCurrentWidget(self.characters_tab)
        elif page_key == ACTORS_PAGE_KEY:
            self.pages_stack.setCurrentWidget(self.actors_page)
        elif episode_page_parts is not None and self.episode_pages.find_script_tab(episode_page_parts[0]) is not None:
            self._show_episode_node(*episode_page_parts)
        else:
            return
        self._current_page_key = page_key
        self.sidebar.select_page(page_key)
        self._update_window_title()
        self._refresh_character_details()

    def _show_episode_node(self, episode_id: str, element_key: str, scene_line: int | None) -> None:
        """The episode itself, one of its sections, a Script list or a scene."""
        self.pages_stack.setCurrentWidget(self.episode_pages)
        self.episode_pages.show_episode(episode_id)
        episode_page = self.episode_pages.get_current_episode_page()
        if element_key == "":
            episode_page.show_default_section()
        elif get_section(element_key) is not None:
            episode_page.show_section(get_section(element_key))
        elif element_key == SCENES_ELEMENT_KEY and scene_line is not None:
            episode_page.show_section(SCRIPT_SECTION)
            episode_page.script_tab.go_to_line(scene_line)
        elif get_list_view_key(element_key) is not None:
            episode_page.show_section(SCRIPT_SECTION)
            episode_page.script_tab.show_view(get_list_view_key(element_key))

    # ----- Navigation layout (what the project tree shows) -----------------------

    def apply_navigation_layout(self, layout: NavigationLayout) -> None:
        """Use and remember a new tree layout (the only place where it changes)."""
        if layout == self.navigation_layout:
            return
        self.navigation_layout = layout
        save_navigation_layout(layout)
        self._apply_navigation_layout_to_pages()
        self._refresh_sidebar()

    def _apply_navigation_layout_to_pages(self) -> None:
        layout = self.navigation_layout
        tab_sections = [get_section(key) for key in layout.list_keys_in(Placement.TAB, EPISODE_LEVEL)]
        shown_list_views = [get_list_view_key(key) for key in layout.list_keys_in(Placement.TAB, SCRIPT_LEVEL)]
        self.episode_pages.set_tab_choices(tab_sections, shown_list_views)
        self.sidebar.set_layout(layout)
        self.navigation_layout_dialog.set_layout(layout)

    def _show_navigation_layout_dialog(self) -> None:
        """View ▸ Customize tree…: non-modal, changes apply at once."""
        self.navigation_layout_dialog.set_layout(self.navigation_layout)
        self.navigation_layout_dialog.show()
        self.navigation_layout_dialog.raise_()
        self.navigation_layout_dialog.activateWindow()

    def _extend_section_tab_menu(self, tab_menu: QMenu, section: str) -> None:
        """Right-click on Script / Rushes / Montage tab: move it to the tree, or hide it."""
        self._add_move_actions(tab_menu, build_section_key(section))

    def _extend_list_button_menu(self, button_menu: QMenu, view_key: str) -> None:
        """Right-click on a Script list button (Dialog, To check…): move it to the tree, or hide it."""
        self._add_move_actions(button_menu, build_list_key(view_key))

    def _add_move_actions(self, menu: QMenu, element_key: str) -> None:
        allowed = get_navigation_element(element_key).allowed
        menu.addAction(self.tr("Move to tree"), lambda: self._move_element(element_key, Placement.TREE))
        if Placement.HIDDEN in allowed:
            menu.addAction(self.tr("Hide"), lambda: self._move_element(element_key, Placement.HIDDEN))
        menu.addSeparator()
        menu.addAction(self.tr("Customize tree…"), self._show_navigation_layout_dialog)

    def _move_element(self, element_key: str, placement: Placement) -> None:
        self.apply_navigation_layout(self.navigation_layout.with_placement(element_key, placement))

    def show_episode_tab(self, tab_index: int) -> None:
        """Go ▸ Script / Rushes / Montage: that tab of the current episode."""
        current_episode_id = self.episode_pages.get_current_script_tab().get_episode().episode_id
        self.show_page(build_episode_page_key(current_episode_id))
        self.episode_pages.get_current_episode_page().show_tab(tab_index)

    def _show_neighbor_episode(self, step: int) -> None:
        self.episode_pages.show_neighbor_episode(step)
        self.show_episode_tab(self.episode_pages.get_current_episode_page().get_current_tab_index())

    def _refresh_sidebar(self) -> None:
        self.sidebar.set_project(self.project_controller.get_project_name(), self.episode_pages.list_episode_titles())
        if self.navigation_layout.is_in(SCENES_ELEMENT_KEY, Placement.TREE):
            self.sidebar.set_episode_scenes(self.episode_pages.list_episode_scenes())

    def _on_current_episode_changed(self, episode_id: str) -> None:
        """Another episode shown (new, imported, previous / next): the sidebar follows."""
        if self.pages_stack.currentWidget() is self.episode_pages:
            self._current_page_key = build_episode_page_key(episode_id)
            self.sidebar.select_page(self._current_page_key)
            self._update_window_title()

    # ----- Menus ----------------------------------------------------------------

    def _build_menus(self) -> None:
        self._build_file_menu()
        self._build_go_menu()
        self._build_application_menu()
        self._build_language_menu()
        self.view_menu = self.menuBar().addMenu("")
        self.show_menu = self.view_menu.addMenu("")
        # A single key: text fields keep it while the user types, so it acts only outside text editing.
        self.toggle_project_tree_action = self._add_menu_action(
            self.show_menu, "view.toggle_project_tree", self._on_toggle_project_tree_triggered, QKeySequence("T")
        )
        self.toggle_project_tree_action.setCheckable(True)
        self.toggle_project_tree_action.setChecked(True)
        self.toggle_navigator_action = self._add_menu_action(
            self.show_menu, "view.toggle_navigator", self._on_toggle_navigator_triggered, QKeySequence("C")
        )
        self.toggle_navigator_action.setCheckable(True)
        self.view_menu.aboutToShow.connect(self._sync_navigator_check)
        self.customize_tree_action = self._add_menu_action(self.view_menu, "view.customize_tree", self._show_navigation_layout_dialog)
        self.color_theme_menu = self.view_menu.addMenu("")
        self.color_theme_actions = self._build_color_theme_actions()
        self.tools_menu = self.menuBar().addMenu("")
        self.ai_analysis_action = self._add_menu_action(self.tools_menu, "tools.ai_analysis", self._show_ai_analysis_dialog)
        self.reanalyze_with_ai_action = self._add_menu_action(
            self.tools_menu, "tools.reanalyze_with_ai", self.episode_pages.start_ai_type_refinement
        )
        self.tools_menu.addSeparator()
        self.rename_character_action = self._add_menu_action(
            self.tools_menu, "character.rename", self._on_rename_character_triggered, _RENAME_CHARACTER_SHORTCUT
        )

    def _build_file_menu(self) -> None:
        """Project actions, then episode actions."""
        self.file_menu = self.menuBar().addMenu("")
        menu = self.file_menu
        self.new_project_action = self._add_menu_action(menu, "file.new_project", self._on_new_project_triggered)
        self.open_project_action = self._add_menu_action(menu, "file.open_project", self._on_open_project_triggered, QKeySequence.StandardKey.Open)
        self.save_project_action = self._add_menu_action(menu, "file.save_project", self.save_project, QKeySequence.StandardKey.Save)
        self.save_project_as_action = self._add_menu_action(menu, "file.save_project_as", self.save_project_as, QKeySequence.StandardKey.SaveAs)
        menu.addSeparator()
        self.new_episode_action = self._add_menu_action(menu, "file.new_episode", self._on_new_episode_triggered, QKeySequence.StandardKey.New)
        self.import_script_action = self._add_menu_action(menu, "file.import_script", self._on_import_script_triggered, QKeySequence("Ctrl+I"))
        self.export_fountain_action = self._add_menu_action(menu, "file.export_fountain", self._on_export_fountain_triggered, QKeySequence("Ctrl+E"))
        self.close_episode_action = self._add_menu_action(menu, "file.close_episode", self.episode_pages.close_current_episode, QKeySequence.StandardKey.Close)
        menu.addSeparator()
        self.quit_action = self._add_menu_action(menu, "file.quit", self.close, QKeySequence.StandardKey.Quit)

    def _build_go_menu(self) -> None:
        """Pages of the project and tabs of the current episode, also reachable with shortcuts."""
        self.go_menu = self.menuBar().addMenu("")
        menu = self.go_menu
        self.go_characters_action = self._add_menu_action(menu, "go.characters", lambda: self.show_page(CHARACTERS_PAGE_KEY), QKeySequence("Ctrl+1"))
        self.go_actors_action = self._add_menu_action(menu, "go.actors", lambda: self.show_page(ACTORS_PAGE_KEY), QKeySequence("Ctrl+2"))
        menu.addSeparator()
        self.go_script_action = self._add_menu_action(menu, "go.script", lambda: self.show_episode_tab(SCRIPT_TAB_INDEX), QKeySequence("Ctrl+3"))
        self.go_rushes_action = self._add_menu_action(menu, "go.rushes", lambda: self.show_episode_tab(RUSHES_TAB_INDEX), QKeySequence("Ctrl+4"))
        self.go_montage_action = self._add_menu_action(menu, "go.montage", lambda: self.show_episode_tab(MONTAGE_TAB_INDEX), QKeySequence("Ctrl+5"))
        menu.addSeparator()
        self.go_previous_episode_action = self._add_menu_action(menu, "go.previous_episode", lambda: self._show_neighbor_episode(-1), QKeySequence("Ctrl+PgUp"))
        self.go_next_episode_action = self._add_menu_action(menu, "go.next_episode", lambda: self._show_neighbor_episode(1), QKeySequence("Ctrl+PgDown"))

    def _build_application_menu(self) -> None:
        """What belongs to the app, not to a project: sound library, settings."""
        self.application_menu = self.menuBar().addMenu("")
        self.sound_library_action = self._add_menu_action(self.application_menu, "application.sound_library", self._show_sound_library)
        self.settings_action = self._add_menu_action(self.application_menu, "application.settings", self._show_settings, QKeySequence.StandardKey.Preferences)
        self.settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)

    def _build_language_menu(self) -> None:
        self.language_menu = self.menuBar().addMenu("")
        group = QActionGroup(self)
        self.language_actions = {}
        for code, name in LANGUAGES.items():
            action = QAction(name, self, checkable=True)
            action.setChecked(code == self._languages.current)
            action.triggered.connect(lambda _checked, c=code: self._change_language(c))
            group.addAction(action)
            self.language_menu.addAction(action)
            self.language_actions[code] = action

    def _add_menu_action(
        self,
        menu: QMenu,
        action_id: str,
        on_triggered: Callable[[], object],
        default_shortcut: QKeySequence | QKeySequence.StandardKey | None = None,
    ) -> QAction:
        """A menu action whose shortcut the user can change (Application ▸ Settings ▸ Shortcuts)."""
        menu_action = QAction(self)
        menu_action.triggered.connect(on_triggered)
        menu.addAction(menu_action)
        self.shortcut_registry.register(action_id, menu_action, default_shortcut or QKeySequence())
        return menu_action

    def _on_toggle_project_tree_triggered(self) -> None:
        """View ▸ Show ▸ Project tree: the sidebar follows the action's check mark."""
        self.sidebar.setVisible(self.toggle_project_tree_action.isChecked())

    def _on_toggle_navigator_triggered(self) -> None:
        """View ▸ Show ▸ Navigator: show or hide the navigator (scenes, characters) of the episode's script."""
        if self.pages_stack.currentWidget() is not self.episode_pages:
            self.show_episode_tab(SCRIPT_TAB_INDEX)  # the panel is in the script: show it there
        script_tab = self.episode_pages.get_current_script_tab()
        script_tab.show_script_tab()  # the navigator is on the Script tab of the feature
        script_tab.set_navigator_shown(not script_tab.is_navigator_shown())
        self._sync_navigator_check()

    def _sync_navigator_check(self) -> None:
        """The panel can also be toggled with ☰ or its right-click menu: the check mark follows."""
        self.toggle_navigator_action.setChecked(self.episode_pages.get_current_script_tab().is_navigator_shown())

    def _build_color_theme_actions(self) -> dict[str, QAction]:
        """Create the exclusive System / Light / Dark actions; return them by theme code."""
        saved_theme_code = QSettings().value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME)
        theme_group = QActionGroup(self)
        theme_actions = {}
        for theme_code in COLOR_THEMES:
            action = QAction(self, checkable=True)
            action.setChecked(theme_code == saved_theme_code)
            action.triggered.connect(lambda _checked, c=theme_code: self._change_color_theme(c))
            theme_group.addAction(action)
            self.color_theme_menu.addAction(action)
            theme_actions[theme_code] = action
        return theme_actions

    def _change_color_theme(self, theme_code: str) -> None:
        """Apply the chosen light/dark theme now and remember it for the next launch."""
        apply_color_theme(theme_code)
        QSettings().setValue(COLOR_THEME_SETTING, theme_code)
        self.color_theme_actions[theme_code].setChecked(True)
        self.settings_dialog.show_choices(self._languages.current, theme_code)

    # ----- Application ----------------------------------------------------------

    # ----- Characters: rename everywhere ----------------------------------------

    def rename_character(self, old_name: str, new_name: str | None = None) -> None:
        """Ask the new name (unless given), ask before merging with another character, then rename everywhere."""
        if new_name is None:
            new_name, is_accepted = QInputDialog.getText(
                self, self.tr("Rename character"), self.tr("New name of {0}, in every episode:").format(old_name), text=old_name
            )
            if not is_accepted:
                return
        new_name = new_name.strip()
        if not new_name:  # the same name is fine: the cues of the names merged into it are rewritten
            return
        other_name = self.project_controller.find_other_character_name(old_name, new_name)
        if other_name and not self._confirm_character_merge(old_name, other_name):
            return
        self.project_controller.rename_character(old_name, other_name or new_name)

    def _confirm_character_merge(self, old_name: str, other_name: str) -> bool:
        answer = QMessageBox.question(
            self,
            self.tr("Merge characters?"),
            self.tr("{1} already exists. Renaming {0} to {1} merges the two characters: every line of {0} goes to {1}.").format(
                old_name, other_name
            ),
        )
        return answer == QMessageBox.StandardButton.Yes

    def _on_rename_character_triggered(self) -> None:
        """The Rename character shortcut: the character the focus is on (in the tree, F2 still renames an episode)."""
        if QApplication.focusWidget() is self.sidebar:
            self.sidebar.edit(self.sidebar.currentIndex())
            return
        character_name = self._find_focused_character_name()
        if character_name:
            self.rename_character(character_name)
        else:
            self.statusBar().showMessage(self.tr("Select a character to rename it."), _STATUS_MESSAGE_MILLISECONDS)

    def _find_focused_character_name(self) -> str:
        if QApplication.focusWidget() is self.characters_tab.characters_tree:
            return self._get_project_character_name(self.characters_tab.get_selected_character_id())
        script_tab = self.episode_pages.get_current_script_tab()
        return script_tab.get_focused_character_name() if script_tab is not None else ""

    def _on_project_character_changed(self, character_id: str, name: str, description: str) -> None:
        """The Characters page edited a name or a description: a new name renames the character everywhere."""
        old_name = self._get_project_character_name(character_id)
        if old_name and name.strip() and normalize_character_name(name) != normalize_character_name(old_name):
            self.rename_character(old_name, name)
        current_name = self._get_project_character_name(character_id)
        if current_name:  # gone when merged into another character
            self.project_controller.change_character(character_id, current_name, description)

    def _get_project_character_name(self, character_id: str) -> str:
        characters_by_id = {character.character_id: character for character in self.project_controller.get_characters()}
        return characters_by_id[character_id].name if character_id in characters_by_id else ""

    def _change_highlight_slot_colors(self, slot_colors: list[str]) -> None:
        """Settings ▸ Highlight: remember the selection colors and use them in every episode now."""
        save_slot_colors(slot_colors)
        self.episode_pages.set_highlight_slot_colors(slot_colors)

    def _show_highlight_settings(self) -> None:
        """The navigator's right-click ▸ Highlight colors…: the settings, on the Highlight tab."""
        self._show_settings()
        self.settings_dialog.show_tab(HIGHLIGHT_TAB_INDEX)

    def _show_settings(self) -> None:
        """Application ▸ Settings…: non-modal, changes apply at once."""
        current_theme_code = QSettings().value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME)
        self.settings_dialog.show_choices(self._languages.current, current_theme_code)
        self.settings_dialog.shortcuts_page.refresh_rows()
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def _build_sound_library_window(self) -> QDialog:
        """Placeholder of the sound library (an application-wide library, shared by every project)."""
        sound_library_window = QDialog(self)
        self.sound_library_label = QLabel()
        self.sound_library_label.setWordWrap(True)
        window_layout = QVBoxLayout(sound_library_window)
        window_layout.addWidget(self.sound_library_label)
        sound_library_window.resize(500, 200)
        return sound_library_window

    def _show_sound_library(self) -> None:
        self.sound_library_window.show()
        self.sound_library_window.raise_()

    def _show_ai_analysis_dialog(self) -> None:
        """Tools > AI analysis… (also the link in the Script tab): non-modal, so the user keeps working."""
        self.ai_analysis_dialog.show()
        self.ai_analysis_dialog.raise_()
        self.ai_analysis_dialog.activateWindow()

    def _on_ai_analysis_toggled(self, is_enabled: bool) -> None:
        if is_enabled:
            self.episode_pages.start_ai_type_refinement()
        else:
            self.episode_pages.stop_ai_type_refinement()

    # ----- Signals --------------------------------------------------------------

    def _connect_signals(self) -> None:
        self._connect_sidebar_signals()
        self._connect_project_signals()
        self._connect_actor_signals()
        self.ai_analysis_dialog.models_downloaded.connect(self.episode_pages.start_ai_type_refinement)
        self.ai_analysis_dialog.ai_analysis_toggled.connect(self._on_ai_analysis_toggled)
        self.episode_pages.ai_analysis_requested.connect(self._show_ai_analysis_dialog)
        self.episode_pages.layout_editing_requested.connect(self._edit_page_layout)
        self.episode_pages.episodes_changed.connect(self._refresh_sidebar)
        self.episode_pages.episodes_changed.connect(self._update_window_title)  # a renamed episode
        self.episode_pages.current_episode_changed.connect(self._on_current_episode_changed)
        self.settings_dialog.language_chosen.connect(self._change_language)
        self.settings_dialog.color_theme_chosen.connect(self._change_color_theme)
        self.settings_dialog.ai_analysis_requested.connect(self._show_ai_analysis_dialog)
        self.settings_dialog.highlight_colors_page.slot_colors_changed.connect(self._change_highlight_slot_colors)
        self.episode_pages.highlight_settings_requested.connect(self._show_highlight_settings)
        self.episode_pages.character_rename_requested.connect(self.rename_character)
        self.episode_pages.character_rename_typed.connect(self.rename_character)
        self.episode_pages.characters_merge_requested.connect(self.project_controller.rename_character)

    def _connect_sidebar_signals(self) -> None:
        self.sidebar.page_requested.connect(self.show_page)
        self.sidebar.episode_renamed.connect(self.episode_pages.rename_episode)
        self.sidebar.episodes_reordered.connect(self.episode_pages.reorder_episodes)
        self.sidebar.new_episode_requested.connect(self._on_new_episode_triggered)
        self.sidebar.import_requested.connect(self._on_import_script_triggered)
        self.sidebar.episode_removal_requested.connect(self.episode_pages.remove_episode)
        self.sidebar.script_files_dropped.connect(self._import_dropped_scripts)
        self.sidebar.layout_change_requested.connect(self.apply_navigation_layout)
        self.sidebar.customize_requested.connect(self._show_navigation_layout_dialog)
        self.episode_pages.element_dropped_as_tab.connect(lambda element_key: self._move_element(element_key, Placement.TAB))

    def _connect_project_signals(self) -> None:
        self.project_controller.project_changed.connect(self._on_project_changed)
        self.project_controller.autosave_failed.connect(self._on_autosave_failed)
        self.characters_tab.character_changed.connect(self._on_project_character_changed)
        self.characters_tab.character_rename_requested.connect(self.rename_character)
        self.characters_tab.characters_merge_requested.connect(self.project_controller.merge_characters)
        self.characters_tab.episode_character_requested.connect(self._show_episode_character)
        self.characters_tab.similar_characters_merge_requested.connect(self.project_controller.merge_characters_named)
        self.characters_tab.similar_characters_dismissed.connect(self.project_controller.dismiss_similar_characters)
        self.characters_tab.character_selected.connect(self._show_character_details)
        self.characters_tab.setup_created.connect(self.project_controller.create_setup)
        self.characters_tab.marker_added_to_setup.connect(self.project_controller.add_marker_to_setup)
        self.characters_tab.marker_staged.connect(self.project_controller.stage_marker)
        self.characters_tab.setup_renamed.connect(self.project_controller.rename_setup)
        self.characters_tab.setup_removed.connect(self.project_controller.remove_setup)
        self.characters_tab.episode_line_requested.connect(self._show_episode_line)
        self.characters_tab.actor_assigned.connect(self.project_controller.set_character_actor)

    def _connect_actor_signals(self) -> None:
        self.actors_page.actor_add_requested.connect(self._add_actor)
        self.actors_page.actor_changed.connect(self.project_controller.change_actor)
        self.actors_page.actor_removal_requested.connect(self._remove_actor)
        self.actors_page.character_cast.connect(self.project_controller.set_character_actor)

    # ----- Project --------------------------------------------------------------

    def _on_project_changed(self) -> None:
        """Window title (with • when unsaved), sidebar, Characters and Actors, refreshed only when they changed."""
        self._update_window_title()
        self._refresh_sidebar()
        shown_characters = (
            self.project_controller.get_characters(),
            self.project_controller.get_character_appearances(),
            self.project_controller.get_setup_line_counts(),
            self.project_controller.get_actors(),
        )
        if shown_characters != self._shown_characters:
            self._shown_characters = shown_characters
            self.characters_tab.set_characters(*shown_characters)
            self._refresh_character_details()
        similar_characters = self.project_controller.get_similar_characters()
        if similar_characters != self._shown_similar_characters:
            self._shown_similar_characters = similar_characters
            self.characters_tab.set_similar_characters(similar_characters)
        self.actors_page.set_people(self.project_controller.get_actors(), self.project_controller.get_characters())

    def _update_window_title(self) -> None:
        """Project — page shown (episode, Characters, Actors) — app: readable even with the tree hidden."""
        unsaved_mark = " •" if self.project_controller.has_unsaved_changes() else ""
        self.setWindowTitle(
            self.tr("{0}{1} — {2} — Easy Saga MP3 Creator").format(
                self.project_controller.get_project_name(), unsaved_mark, self._get_shown_page_name()
            )
        )

    def _get_shown_page_name(self) -> str:
        if self.pages_stack.currentWidget() is self.characters_tab:
            return self.tr("Characters")
        if self.pages_stack.currentWidget() is self.actors_page:
            return self.tr("Actors")
        return self.episode_pages.get_current_script_tab().get_title()

    def _on_new_project_triggered(self) -> None:
        if self.confirm_unsaved_changes():
            self.project_controller.new_project(self.tr("Untitled project"))
            self._show_current_episode()

    def _on_open_project_triggered(self) -> None:
        """File > Open project…: choose a project folder (.esaga)."""
        if not self.confirm_unsaved_changes():
            return
        chosen_folder = QFileDialog.getExistingDirectory(self, self.tr("Open project (a .esaga folder)"), self._get_projects_folder())
        if chosen_folder:
            self.open_project(Path(chosen_folder))

    def open_project(self, project_folder: Path) -> bool:
        """Show a saved project; tell the user what could not be read."""
        if not is_project_folder(project_folder):
            QMessageBox.warning(self, self.tr("Cannot open project"), self.tr("{0} is not a project folder.").format(project_folder.name))
            return False
        try:
            loaded_project = self.project_controller.open_project(project_folder)
        except ProjectFileError as error:
            QMessageBox.warning(self, self.tr("Cannot open project"), self.tr("{0} could not be read:\n{1}").format(project_folder.name, error))
            return False
        if loaded_project.unreadable_episode_files:
            QMessageBox.warning(
                self,
                self.tr("Damaged episodes"),
                self.tr("These episode files could not be read and were left out:\n{0}").format(
                    "\n".join(loaded_project.unreadable_episode_files)
                ),
            )
        self._show_current_episode()
        return True

    def save_project(self) -> bool:
        """File > Save project: in its folder, or ask for one the first time."""
        if self.project_controller.project_folder is None:
            return self.save_project_as()
        return self._save_project_in(None)

    def save_project_as(self) -> bool:
        """File > Save project as…: a new project folder (name.esaga)."""
        default_path = Path(self._get_projects_folder()) / (self.project_controller.get_project_name() + PROJECT_FOLDER_SUFFIX)
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self, self.tr("Save project"), str(default_path), self.tr("Easy Saga projects (*{0})").format(PROJECT_FOLDER_SUFFIX)
        )
        if not chosen_path:
            return False
        project_folder = Path(chosen_path)
        if project_folder.suffix != PROJECT_FOLDER_SUFFIX:
            project_folder = project_folder.with_name(project_folder.name + PROJECT_FOLDER_SUFFIX)
        if project_folder.is_file():
            QMessageBox.warning(self, self.tr("Cannot save project"), self.tr("{0} is a file, not a project folder.").format(project_folder.name))
            return False
        return self._save_project_in(project_folder)

    def _save_project_in(self, project_folder: Path | None) -> bool:
        try:
            self.project_controller.save(project_folder)
        except OSError as error:
            QMessageBox.warning(self, self.tr("Cannot save project"), self.tr("The project could not be written:\n{0}").format(error))
            return False
        self.statusBar().showMessage(self.tr("Project saved"), _STATUS_MESSAGE_MILLISECONDS)
        return True

    def confirm_unsaved_changes(self) -> bool:
        """Before closing the project: a saved project is just saved; an untitled one asks. False means cancel."""
        if not self.project_controller.has_unsaved_changes():
            return True
        if self.project_controller.project_folder is not None:
            return self.save_project()
        answer = QMessageBox.question(
            self,
            self.tr("Unsaved project"),
            self.tr("Save the project “{0}”?").format(self.project_controller.get_project_name()),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save_project_as()
        return answer == QMessageBox.StandardButton.Discard

    def _reopen_last_project(self) -> None:
        """Open the project of the previous session, if it is still there."""
        last_folder = QSettings().value(LAST_PROJECT_FOLDER_SETTING, "")
        if last_folder and is_project_folder(Path(last_folder)):
            self.open_project(Path(last_folder))

    def _get_projects_folder(self) -> str:
        """Folder proposed in the project dialogs: the one of the last project."""
        last_folder = QSettings().value(LAST_PROJECT_FOLDER_SETTING, "")
        return str(Path(last_folder).parent) if last_folder else str(Path.home())

    def _on_autosave_failed(self, error_message: str) -> None:
        self.statusBar().showMessage(self.tr("Automatic save failed: {0}").format(error_message))

    # ----- Episodes, characters, actors, layouts --------------------------------

    def _show_current_episode(self) -> None:
        self._refresh_sidebar()
        self.show_page(build_episode_page_key(self.episode_pages.get_current_script_tab().get_episode().episode_id))

    def _on_new_episode_triggered(self) -> None:
        self.episode_pages.add_new_episode()
        self._show_current_episode()

    def _on_import_script_triggered(self) -> None:
        """File > Import script…: each chosen script becomes an episode."""
        self._show_current_episode()
        self.episode_pages.get_current_script_tab().choose_script_files()

    def _import_dropped_scripts(self, script_paths: list[Path]) -> None:
        self.episode_pages.import_script_files(script_paths)
        self._show_current_episode()

    def _on_export_fountain_triggered(self) -> None:
        self._show_current_episode()
        self.episode_pages.get_current_script_tab().export_fountain()

    def _show_episode_character(self, episode_id: str, character_name: str) -> None:
        """From the Characters page: the episode's Script tab, on the character's lines."""
        script_tab = self.episode_pages.find_script_tab(episode_id)
        if script_tab is None:
            return
        self.show_page(build_episode_page_key(episode_id))
        self.episode_pages.get_current_episode_page().show_tab(SCRIPT_TAB_INDEX)
        script_tab.show_character(character_name)

    def _show_character_details(self, character_id: str) -> None:
        self.characters_tab.show_character_details(*self.project_controller.get_character_details(character_id))

    def _refresh_character_details(self) -> None:
        """The selected character's lines and setups, only while the Characters page is shown (cheap otherwise)."""
        selected_character_id = self.characters_tab.get_selected_character_id()
        if selected_character_id and self.pages_stack.currentWidget() is self.characters_tab:
            self._show_character_details(selected_character_id)

    def _show_episode_line(self, episode_id: str, line_index: int) -> None:
        """From a character's line in the Characters page: that line in its episode's script."""
        script_tab = self.episode_pages.find_script_tab(episode_id)
        if script_tab is None:
            return
        self.show_page(build_episode_page_key(episode_id))
        self.episode_pages.get_current_episode_page().show_tab(SCRIPT_TAB_INDEX)
        script_tab.go_to_line(line_index)

    def _add_actor(self) -> None:
        """+ Actor: a new actor, selected, with the cursor in their name."""
        actor_id = self.project_controller.add_actor(self.tr("New actor"))
        self.actors_page.select_actor(actor_id)

    def _remove_actor(self, actor_id: str) -> None:
        actor_names = {actor.actor_id: actor.name for actor in self.project_controller.get_actors()}
        answer = QMessageBox.question(
            self,
            self.tr("Remove actor"),
            self.tr("Remove “{0}”? Their characters will have no actor.").format(actor_names.get(actor_id, "")),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.project_controller.remove_actor(actor_id)

    def _edit_page_layout(self, page_layout: ScriptPageLayout, is_new: bool) -> None:
        """Create a layout (from the current one) or edit one of the user's layouts, then use it."""
        page_layouts = self.project_controller.get_page_layouts()
        if is_new:
            base_layout = US_PODCAST_LAYOUT if page_layout.uses_source_formatting else page_layout
            new_name = self.tr("My layout {0}").format(len(page_layouts) + 1)
            page_layout = build_custom_layout(base_layout, page_layouts, new_name)
        layout_dialog = PageLayoutDialog(page_layout, can_delete=not is_new, parent=self)
        if not layout_dialog.exec():
            return
        other_layouts = tuple(existing for existing in page_layouts if existing.key != page_layout.key)
        if layout_dialog.is_deletion_requested:
            self.project_controller.set_page_layouts(other_layouts)
            return
        edited_layout = layout_dialog.get_page_layout()
        kept_order_layouts = tuple(edited_layout if existing.key == page_layout.key else existing for existing in page_layouts)
        self.project_controller.set_page_layouts(kept_order_layouts if not is_new else (*other_layouts, edited_layout))
        self.episode_pages.get_current_script_tab().show_page_layout(edited_layout.key)

    # ----- Window ---------------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        """Save a saved project, or ask about an untitled one, before quitting."""
        if self.confirm_unsaved_changes():
            event.accept()
        else:
            event.ignore()

    def _change_language(self, code: str) -> None:
        if self._languages.set_language(code):
            QSettings().setValue("language", code)
            self.language_actions[code].setChecked(True)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        self._update_window_title()
        self.file_menu.setTitle(self.tr("&File"))
        self.new_project_action.setText(self.tr("New &project"))
        self.open_project_action.setText(self.tr("&Open project…"))
        self.save_project_action.setText(self.tr("&Save project"))
        self.save_project_as_action.setText(self.tr("Save project &as…"))
        self.new_episode_action.setText(self.tr("&New episode"))
        self.import_script_action.setText(self.tr("&Import script…"))
        self.export_fountain_action.setText(self.tr("&Export script as Fountain…"))
        self.close_episode_action.setText(self.tr("&Close episode"))
        self.quit_action.setText(self.tr("&Quit"))
        self.go_menu.setTitle(self.tr("&Go"))
        self.go_characters_action.setText(self.tr("Characters"))
        self.go_actors_action.setText(self.tr("Actors"))
        self.go_script_action.setText(self.tr("Script of the episode"))
        self.go_rushes_action.setText(self.tr("Rushes of the episode"))
        self.go_montage_action.setText(self.tr("Montage of the episode"))
        self.go_previous_episode_action.setText(self.tr("Previous episode"))
        self.go_next_episode_action.setText(self.tr("Next episode"))
        self.application_menu.setTitle(self.tr("&Application"))
        self.sound_library_action.setText(self.tr("Sound library…"))
        self.settings_action.setText(self.tr("Settings…"))
        self.sound_library_window.setWindowTitle(self.tr("Sound library"))
        self.sound_library_label.setText(
            self.tr("Coming soon: the sound design and music library, shared by all your projects.")
        )
        self.language_menu.setTitle(self.tr("&Language"))
        self.view_menu.setTitle(self.tr("&View"))
        self.show_menu.setTitle(self.tr("Show"))
        self.toggle_project_tree_action.setText(self.tr("Project tree"))
        self.toggle_navigator_action.setText(self.tr("Navigator"))
        self.customize_tree_action.setText(self.tr("Customize tree…"))
        self.color_theme_menu.setTitle(self.tr("Theme"))
        self.color_theme_actions["system"].setText(self.tr("System"))
        self.color_theme_actions["light"].setText(self.tr("Light"))
        self.color_theme_actions["dark"].setText(self.tr("Dark"))
        self.tools_menu.setTitle(self.tr("&Tools"))
        self.ai_analysis_action.setText(self.tr("AI analysis…"))
        self.reanalyze_with_ai_action.setText(self.tr("Re-analyze script with AI"))
        self.rename_character_action.setText(self.tr("Rename character…"))
