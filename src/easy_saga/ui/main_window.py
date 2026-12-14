"""Main window: the navigation sidebar on the left, the chosen page on the right.

Three levels, as in `features_txt/00_architecture.txt`:
- the project (sidebar top): its characters across episodes, its actors;
- each episode (sidebar, under "Episodes"): its page with the Script | Rushes | Montage tabs;
- the application (View ▸ Sound library…, Settings…): sound library, settings (shortcuts, language…).
The File menu works on the project (a folder holding every episode, the characters, the actors
and the layouts): new, open, save. A saved project is also saved automatically after each
change. The last project is reopened at startup.

The window assembles the pages and its collaborators (menus, project files, character renaming, the navigation
layout) and wires them; it routes the pages (`show_page`).
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow, QMessageBox, QSplitter

from easy_saga.i18n import LANGUAGE_SETTING, LanguageManager
from easy_saga.ui.appearance_controller import AppearanceController
from easy_saga.ui.application.accessibility_dialog import AccessibilityDialog
from easy_saga.ui.application.ai_analysis_dialog import AiAnalysisDialog
from easy_saga.ui.application.rush_analysis_dialog import RushAnalysisDialog
from easy_saga.ui.application.settings_dialog import HIGHLIGHT_TAB_INDEX, REAPER_TAB_INDEX, SettingsDialog
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.application.sound_library.sound_library_window import SoundLibraryWindow
from easy_saga.ui.application.translation_editor_dialog import TranslationEditorDialog
from easy_saga.ui.character_rename_flow import CharacterRenameFlow
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING, DEFAULT_COLOR_THEME
from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.highlight_colors import save_slot_colors
from easy_saga.ui.common.keyboard_context_menu import install_keyboard_context_menu
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.speech_transcription import get_speech_transcription
from easy_saga.ui.common.window_display import show_in_front
from easy_saga.ui.docking_controller import DockingController
from easy_saga.ui.docking_menu import DockingMenu
from easy_saga.ui.episode.episode_page import (
    FINISH_TAB_INDEX,
    MONTAGE_TAB_INDEX,
    RUSHES_TAB_INDEX,
    SCRIPT_SECTION,
    SCRIPT_TAB_INDEX,
    SOUND_DESIGN_TAB_INDEX,
)
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.main_menus import MainMenus
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    CHARACTERS_PAGE_KEY,
    SCENES_ELEMENT_KEY,
    NavigationLayout,
    Placement,
    build_episode_page_key,
    get_list_view_key,
    get_section,
    parse_episode_page_key,
)
from easy_saga.ui.navigation.navigation_layout_controller import NavigationLayoutController
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar
from easy_saga.ui.navigation.sidebar_panel import SidebarPanel
from easy_saga.ui.page_layout_editing import PageLayoutEditing
from easy_saga.ui.project.actors.actors_page import ActorsPage
from easy_saga.ui.project.characters.project_characters_tab import ProjectCharactersTab
from easy_saga.ui.project_controller import ProjectController
from easy_saga.ui.project_file_actions import ProjectFileActions

_SIDEBAR_WIDTH = 220
_TREE_VISIBLE_SETTING = "window/tree_visible"
_DEFAULT_WINDOW_SIZE = (1300, 800)


class MainWindow(QMainWindow):
    """The main window: the navigation sidebar on the left, the chosen page on the right."""

    def __init__(self, languages: LanguageManager) -> None:
        super().__init__()
        self._languages = languages
        self.resize(*_DEFAULT_WINDOW_SIZE)
        self._shown_characters: tuple = ()
        self._shown_similar_characters: list = []
        self.shortcut_registry = ShortcutRegistry()
        self._build_pages()
        self.project_controller = ProjectController(self.episode_pages, self.tr("Untitled project"), self)
        self.project_files = ProjectFileActions(self, self.project_controller)
        self.rename_flow = CharacterRenameFlow(
            self, self.project_controller, (self.sidebar, self.characters_tab, self.episode_pages)
        )
        # Kept between openings, so a download goes on when the dialog is closed.
        self.ai_analysis_dialog = AiAnalysisDialog(self)
        self.rush_analysis_dialog = RushAnalysisDialog(self)
        self.accessibility_dialog = AccessibilityDialog(lambda: self._languages.current, self)
        self.translation_editor_dialog = TranslationEditorDialog(languages, self)
        self.menus = MainMenus(self, self.shortcut_registry, languages.current)
        self.settings_dialog = SettingsDialog(self.shortcut_registry, self)
        self.appearance = AppearanceController(self.menus, self.settings_dialog)
        self.sound_library_window = SoundLibraryWindow(self, self.episode_pages.list_sound_design_texts)
        self.navigation = NavigationLayoutController(self, self.sidebar, self.episode_pages)
        self.page_layout_editing = PageLayoutEditing(self, self.project_controller, self.episode_pages)
        self.docking = DockingController(self, self.episode_pages, self.sound_library_window, self.shortcut_registry)
        self.docking_menu = DockingMenu(self.menus.undock_menu, self.docking)
        install_keyboard_context_menu(self)  # Shift+F10 / Menu key: the right-click menu of the focused control
        self._connect_menus()
        self._connect_dialogs()
        self._connect_pages()
        self._connect_project()
        self.menus.toggle_project_tree_action.setChecked(QSettings().value(_TREE_VISIBLE_SETTING, True, type=bool))
        self._toggle_project_tree()
        self._update_window_title()
        self._refresh_sidebar()
        self._show_current_episode()
        self.project_files.reopen_last_project()
        follow_changes(self, on_language_change=self._update_window_title)

    @property
    def navigation_layout(self) -> NavigationLayout:
        """Where each navigation element is: tree, tab or hidden."""
        return self.navigation.layout

    # ----- Pages ----------------------------------------------------------------

    def show_page(self, page_key: str) -> None:
        """Show a page of the sidebar: project characters, actors, an episode or one of its nodes."""
        episode_page_parts = parse_episode_page_key(page_key)
        project_pages = {CHARACTERS_PAGE_KEY: self.characters_tab, ACTORS_PAGE_KEY: self.actors_page}
        if page_key in project_pages:
            if not self.pages_stack.show_page(project_pages[page_key]):
                return  # open elsewhere: brought to the front, the page shown here does not change
        elif episode_page_parts is not None and self.episode_pages.find_script_tab(episode_page_parts[0]) is not None:
            self._show_episode_node(*episode_page_parts)
        else:
            return
        self.sidebar.select_page(page_key)
        self._update_window_title()
        self._refresh_character_details()

    def show_episode_tab(self, tab_index: int) -> None:
        """Go ▸ Script / Rushes / Montage: that tab of the current episode."""
        self._show_current_episode()
        self.episode_pages.get_current_episode_page().show_tab(tab_index)

    def apply_navigation_layout(self, layout: NavigationLayout) -> None:
        """Place the navigation elements as the layout says."""
        self.navigation.apply_layout(layout)

    def rename_character(self, old_name: str, new_name: str | None = None) -> None:
        """Rename a character in the project (asking the name when not given)."""
        self.rename_flow.rename_character(old_name, new_name)

    def save_project_as(self) -> bool:
        """Save the project in a file the user chooses; True when saved."""
        return self.project_files.save_project_as()

    def _build_pages(self) -> None:
        self.sidebar = NavigationSidebar()
        self.episode_pages = EpisodePages()
        self.characters_tab = ProjectCharactersTab()
        self.actors_page = ActorsPage()
        self.pages_stack = AreaStack()
        for page in (self.episode_pages, self.characters_tab, self.actors_page):
            self.pages_stack.addWidget(page)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.sidebar_panel = SidebarPanel(self.sidebar)  # the logo above the tree
        splitter.addWidget(self.sidebar_panel.home)
        splitter.addWidget(self.pages_stack)
        splitter.setStretchFactor(1, 1)
        default_sizes = [_SIDEBAR_WIDTH, _DEFAULT_WINDOW_SIZE[0] - _SIDEBAR_WIDTH]
        remember_splitter_sizes(splitter, "window/splitter_state", default_sizes)
        self.pages_stack.page_needed.connect(lambda _page: self._show_current_episode())
        self.setCentralWidget(splitter)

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

    def _show_current_episode(self) -> None:
        self._refresh_sidebar()
        self.show_page(build_episode_page_key(self.episode_pages.get_current_script_tab().get_episode().episode_id))

    def _show_neighbor_episode(self, step: int) -> None:
        self.episode_pages.show_neighbor_episode(step)
        self.show_episode_tab(self.episode_pages.get_current_episode_page().get_current_tab_index())

    def _show_in_episode_script(self, episode_id: str, show_in_script_tab: Callable[[ScriptTab], None]) -> None:
        """From the Characters page: the episode's Script tab, then `show_in_script_tab(script_tab)`."""
        script_tab = self.episode_pages.find_script_tab(episode_id)
        if script_tab is not None:
            self.show_page(build_episode_page_key(episode_id))
            self.episode_pages.get_current_episode_page().show_tab(SCRIPT_TAB_INDEX)
            show_in_script_tab(script_tab)

    def _on_current_episode_changed(self, episode_id: str) -> None:
        """Another episode shown (new, imported, previous / next): the sidebar follows."""
        if self.pages_stack.currentWidget() is self.episode_pages:
            self.sidebar.select_page(build_episode_page_key(episode_id))
            self._update_window_title()

    def _refresh_sidebar(self) -> None:
        self.sidebar.set_project(self.project_controller.get_project_name(), self.episode_pages.list_episode_titles())
        if self.navigation_layout.is_in(SCENES_ELEMENT_KEY, Placement.TREE):
            self.sidebar.set_episode_scenes(self.episode_pages.list_episode_scenes())

    def _refresh_character_details(self) -> None:
        """The selected character's lines and setups, only while the Characters page is shown (cheap otherwise)."""
        selected_character_id = self.characters_tab.get_selected_character_id()
        if selected_character_id and self.characters_tab.is_shown_anywhere():
            self._show_character_details(selected_character_id)

    def _show_character_details(self, character_id: str) -> None:
        self.characters_tab.show_character_details(*self.project_controller.get_character_details(character_id))

    def _update_window_title(self) -> None:
        """Project — page shown (episode, Characters, Actors) — app: readable even with the tree hidden."""
        unsaved_mark = " •" if self.project_controller.has_unsaved_changes() else ""
        if self.pages_stack.currentWidget() is self.characters_tab:
            page_name = self.tr("Characters")
        elif self.pages_stack.currentWidget() is self.actors_page:
            page_name = self.tr("Actors")
        else:
            page_name = self.episode_pages.get_current_script_tab().get_title()
        self.setWindowTitle(
            self.tr("{0}{1} — {2} — Easy Saga MP3 Creator").format(
                self.project_controller.get_project_name(), unsaved_mark, page_name
            )
        )

    # ----- Wiring ------------------------------------------------------------------

    def _connect_menus(self) -> None:
        menus, project_files, episode_pages = self.menus, self.project_files, self.episode_pages
        menus.open_recent_menu.aboutToShow.connect(lambda: project_files.fill_recent_menu(menus.open_recent_menu))
        triggered_handlers = {
            menus.new_project_action: project_files.new_project,
            menus.open_project_action: project_files.choose_project_to_open,
            menus.save_project_action: project_files.save_project,
            menus.save_project_as_action: project_files.save_project_as,
            menus.new_episode_action: self._on_new_episode_triggered,
            menus.import_script_action: lambda: self._on_current_script_tab(
                lambda tab: tab.loading.choose_script_files()
            ),
            menus.export_fountain_action: lambda: self._on_current_script_tab(
                lambda tab: tab.export_actions.open_export_dialog()
            ),
            menus.close_episode_action: episode_pages.close_current_episode,
            menus.quit_action: self.close,
            menus.go_characters_action: lambda: self.show_page(CHARACTERS_PAGE_KEY),
            menus.go_actors_action: lambda: self.show_page(ACTORS_PAGE_KEY),
            menus.go_script_action: lambda: self.show_episode_tab(SCRIPT_TAB_INDEX),
            menus.go_rushes_action: lambda: self.show_episode_tab(RUSHES_TAB_INDEX),
            menus.go_sound_design_action: lambda: self.show_episode_tab(SOUND_DESIGN_TAB_INDEX),
            menus.go_montage_action: lambda: self.show_episode_tab(MONTAGE_TAB_INDEX),
            menus.go_finish_action: lambda: self.show_episode_tab(FINISH_TAB_INDEX),
            menus.go_previous_episode_action: lambda: self._show_neighbor_episode(-1),
            menus.go_next_episode_action: lambda: self._show_neighbor_episode(1),
            menus.sound_library_action: self.sound_library_window.show_window,
            menus.settings_action: self._show_settings,
            menus.toggle_project_tree_action: self._toggle_project_tree,
            menus.toggle_navigator_action: lambda: self._toggle_navigator(is_scenes_only=False),
            menus.toggle_scenes_action: lambda: self._toggle_navigator(is_scenes_only=True),
            menus.customize_tree_action: self.navigation.show_layout_dialog,
            menus.put_everything_back_action: self.docking.put_everything_back,
            menus.ai_analysis_action: self._show_ai_analysis_dialog,
            menus.rush_analysis_action: self._show_rush_analysis_dialog,
            menus.sound_analysis_action: self.sound_library_window.show_analysis_settings,
            menus.reanalyze_with_ai_action: episode_pages.start_ai_type_refinement,
            menus.rename_character_action: self.rename_flow.rename_focused_character,
            menus.undo_rename_action: self.rename_flow.undo_last_rename,
            menus.accessibility_action: lambda: show_in_front(self.accessibility_dialog),
            menus.edit_translations_action: lambda: show_in_front(self.translation_editor_dialog),
        }
        for menu_action, on_triggered in triggered_handlers.items():
            menu_action.triggered.connect(lambda _checked=False, handler=on_triggered: handler())
        for language_code, language_action in menus.language_actions.items():
            language_action.triggered.connect(lambda _checked, code=language_code: self._change_language(code))
        menus.view_menu.aboutToShow.connect(self._sync_navigator_check)
        menus.tools_menu.aboutToShow.connect(lambda: self.rename_flow.update_undo_action(menus.undo_rename_action))

    def _connect_dialogs(self) -> None:
        self.ai_analysis_dialog.models_downloaded.connect(self.episode_pages.start_ai_type_refinement)
        self.ai_analysis_dialog.ai_analysis_toggled.connect(self._on_ai_analysis_toggled)
        self.settings_dialog.language_chosen.connect(self._change_language)
        self.settings_dialog.ai_analysis_requested.connect(self._show_ai_analysis_dialog)
        self.settings_dialog.speech_settings_requested.connect(self._show_rush_analysis_dialog)
        self.settings_dialog.highlight_colors_page.slot_colors_changed.connect(self._change_highlight_slot_colors)
        self.navigation.layout_changed.connect(self._refresh_sidebar)
        self.project_files.project_shown.connect(self._show_current_episode)

    def _connect_pages(self) -> None:
        episode_pages = self.episode_pages
        episode_pages.ai_analysis_requested.connect(self._show_ai_analysis_dialog)
        episode_pages.speech_settings_requested.connect(self._show_rush_analysis_dialog)
        episode_pages.sound_library_requested.connect(self.sound_library_window.show_window)
        self.rush_analysis_dialog.waiting_rushes_can_start.connect(episode_pages.start_waiting_rushes)
        self.rush_analysis_dialog.matching_settings_changed.connect(episode_pages.link_rushes_again)
        get_speech_transcription().finished.connect(lambda *_result: self.rush_analysis_dialog.show_measured_speeds())
        episode_pages.layout_editing_requested.connect(self.page_layout_editing.edit_layout)
        episode_pages.episodes_changed.connect(self._refresh_sidebar)
        episode_pages.episodes_changed.connect(self._update_window_title)  # a renamed episode
        episode_pages.current_episode_changed.connect(self._on_current_episode_changed)
        episode_pages.highlight_settings_requested.connect(self._show_highlight_settings)
        episode_pages.reaper_settings_requested.connect(self.show_reaper_settings)
        episode_pages.character_rename_requested.connect(self.rename_character)
        episode_pages.character_rename_typed.connect(self.rename_character)
        episode_pages.characters_merge_requested.connect(self.project_controller.rename_character)
        self.sidebar.page_requested.connect(self.show_page)
        self.sidebar.episode_renamed.connect(episode_pages.rename_episode)
        self.sidebar.episodes_reordered.connect(episode_pages.reorder_episodes)
        self.sidebar.new_episode_requested.connect(self._on_new_episode_triggered)
        self.sidebar.import_requested.connect(self.menus.import_script_action.trigger)
        self.sidebar.episode_removal_requested.connect(episode_pages.remove_episode)
        self.sidebar.script_files_dropped.connect(self._import_dropped_scripts)
        self.actors_page.actor_add_requested.connect(self._add_actor)
        self.actors_page.actor_changed.connect(self.project_controller.change_actor)
        self.actors_page.actor_removal_requested.connect(self._remove_actor)
        self.actors_page.character_cast.connect(self.project_controller.set_character_actor)

    def _connect_project(self) -> None:
        controller, characters_tab = self.project_controller, self.characters_tab
        controller.project_changed.connect(self._on_project_changed)
        characters_tab.character_changed.connect(self.rename_flow.on_project_character_changed)
        characters_tab.character_rename_requested.connect(self.rename_character)
        characters_tab.characters_merge_requested.connect(controller.merge_characters)
        characters_tab.episode_character_requested.connect(
            lambda episode_id, name: self._show_in_episode_script(episode_id, lambda tab: tab.show_character(name))
        )
        characters_tab.episode_line_requested.connect(
            lambda episode_id, line_index: self._show_in_episode_script(
                episode_id, lambda tab: tab.go_to_line(line_index)
            )
        )
        characters_tab.similar_characters_merge_requested.connect(controller.merge_characters_named)
        characters_tab.similar_characters_dismissed.connect(controller.dismiss_similar_characters)
        characters_tab.character_selected.connect(self._show_character_details)
        characters_tab.setup_created.connect(controller.create_setup)
        characters_tab.marker_added_to_setup.connect(controller.add_marker_to_setup)
        characters_tab.marker_staged.connect(controller.stage_marker)
        characters_tab.setup_renamed.connect(controller.rename_setup)
        characters_tab.setup_removed.connect(controller.remove_setup)
        characters_tab.actor_assigned.connect(controller.set_character_actor)

    # ----- Handlers ------------------------------------------------------------------

    def _on_project_changed(self) -> None:
        """Window title (with • when unsaved), sidebar, Characters and Actors, refreshed only when they changed."""
        self._update_window_title()
        self._refresh_sidebar()
        controller = self.project_controller
        shown_characters = (
            controller.get_characters(),
            controller.get_character_appearances(),
            controller.get_setup_line_counts(),
            controller.get_actors(),
        )
        if shown_characters != self._shown_characters:
            self._shown_characters = shown_characters
            self.characters_tab.set_characters(*shown_characters)
            self._refresh_character_details()
        similar_characters = controller.get_similar_characters()
        if similar_characters != self._shown_similar_characters:
            self._shown_similar_characters = similar_characters
            self.characters_tab.set_similar_characters(similar_characters)
        self.actors_page.set_people(controller.get_actors(), controller.get_characters())

    def _on_new_episode_triggered(self) -> None:
        self.episode_pages.add_new_episode()
        self._show_current_episode()

    def _on_current_script_tab(self, script_tab_action: Callable[[ScriptTab], None]) -> None:
        """File ▸ Import script… / Export…: on the current episode, shown first."""
        self._show_current_episode()
        script_tab_action(self.episode_pages.get_current_script_tab())

    def _import_dropped_scripts(self, script_paths: list[Path]) -> None:
        self.episode_pages.import_script_files(script_paths)
        self._show_current_episode()

    def _toggle_project_tree(self) -> None:
        is_shown = self.menus.toggle_project_tree_action.isChecked()
        self.sidebar_panel.home.setVisible(is_shown)
        QSettings().setValue(_TREE_VISIBLE_SETTING, is_shown)

    def _toggle_navigator(self, is_scenes_only: bool) -> None:
        """View ▸ Show ▸ Navigator, or ▸ Scenes (a hidden navigator then shows with its scenes), on the Script tab."""
        if self.pages_stack.currentWidget() is not self.episode_pages:
            self.show_episode_tab(SCRIPT_TAB_INDEX)
        script_tab = self.episode_pages.get_current_script_tab()
        script_tab.show_script_tab()
        if is_scenes_only:
            are_scenes_shown = not (script_tab.is_navigator_shown() and script_tab.navigator.is_scenes_shown())
            script_tab.navigator.set_scenes_shown(are_scenes_shown)
            script_tab.set_navigator_shown(script_tab.is_navigator_shown() or are_scenes_shown)
        else:
            script_tab.set_navigator_shown(not script_tab.is_navigator_shown())
        self._sync_navigator_check()

    def _sync_navigator_check(self) -> None:
        """The panels can also be toggled with ☰ or their right-click menus: the check marks follow."""
        script_tab = self.episode_pages.get_current_script_tab()
        is_navigator_shown = script_tab.is_navigator_shown()
        self.menus.toggle_navigator_action.setChecked(is_navigator_shown)
        self.menus.toggle_scenes_action.setChecked(is_navigator_shown and script_tab.navigator.is_scenes_shown())

    def _show_settings(self) -> None:
        """Settings…: non-modal, changes apply at once."""
        current_appearance = QSettings().value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME)
        self.settings_dialog.show_choices(self._languages.current, current_appearance)
        self.appearance.show_current_choices()
        self.settings_dialog.shortcuts_page.refresh_rows()
        show_in_front(self.settings_dialog)

    def show_reaper_settings(self) -> None:
        """Script's "Nothing comes from Reaper" message: the settings, on the Reaper tab."""
        self._show_settings()
        self.settings_dialog.show_tab(REAPER_TAB_INDEX)

    def _show_highlight_settings(self) -> None:
        """The navigator's right-click ▸ Highlight colors…: the settings, on the Highlight tab."""
        self._show_settings()
        self.settings_dialog.show_tab(HIGHLIGHT_TAB_INDEX)

    def _change_highlight_slot_colors(self, slot_colors: list[str]) -> None:
        """Settings ▸ Highlight: remember the selection colors and use them in every episode now."""
        save_slot_colors(slot_colors)
        self.episode_pages.set_highlight_slot_colors(slot_colors)

    def _change_language(self, code: str) -> None:
        if self._languages.set_language(code):
            QSettings().setValue(LANGUAGE_SETTING, code)
            self.menus.check_language(code)

    def _show_ai_analysis_dialog(self) -> None:
        """Tools > AI analysis… (also the link in the Script tab): non-modal, so the user keeps working."""
        show_in_front(self.ai_analysis_dialog)

    def _show_rush_analysis_dialog(self) -> None:
        """Tools > Rush analysis… (also the link in a rush): non-modal, so the user keeps working."""
        show_in_front(self.rush_analysis_dialog)

    def _on_ai_analysis_toggled(self, is_enabled: bool) -> None:
        if is_enabled:
            self.episode_pages.start_ai_type_refinement()
        else:
            self.episode_pages.stop_ai_type_refinement()

    def _add_actor(self) -> None:
        """+ Actor: a new actor, selected, with the cursor in their name."""
        self.actors_page.select_actor(self.project_controller.add_actor(self.tr("New actor")))

    def _remove_actor(self, actor_id: str) -> None:
        actor_names = {actor.actor_id: actor.name for actor in self.project_controller.get_actors()}
        answer = QMessageBox.question(
            self,
            self.tr("Remove actor"),
            self.tr("Remove “{0}”? Their characters will have no actor.").format(actor_names.get(actor_id, "")),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.project_controller.remove_actor(actor_id)

    # ----- Window ---------------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        """Save a saved project, or ask about an untitled one, before quitting."""
        self.docking.begin_closing()
        if self.project_files.confirm_unsaved_changes():
            self.docking.close()
            event.accept()
        else:
            self.docking.cancel_closing()
            event.ignore()
