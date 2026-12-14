"""The main window: language switch, the first episode, importing scripts as episodes, the menus (File, Go, Language,
View, Tools, Help), the project tree beside the pages, the window title and the shortcuts that work outside text
editing."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.i18n import LanguageManager
from easy_saga.ui.application.settings_dialog import HIGHLIGHT_TAB_INDEX
from easy_saga.ui.common.highlight_colors import load_slot_colors
from easy_saga.ui.main_window import MainWindow
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    CHARACTERS_PAGE_KEY,
    build_episode_page_key,
)
from main_window_fixtures import (
    _build_window,
    _import_two_episodes,
)


def test_language_switch_updates_labels(qtbot, qapp):
    languages = LanguageManager()
    window = MainWindow(languages)
    qtbot.addWidget(window)
    assert window.menus.go_actors_action.text() == "Actors"

    assert languages.set_language("fr")
    qapp.processEvents()
    assert window.menus.go_actors_action.text() == "Comédiens"
    assert window.menus.language_menu.title() == "&Langue"

    assert languages.set_language("en")
    qapp.processEvents()
    assert window.menus.go_actors_action.text() == "Actors"


def test_the_app_starts_in_the_editor_of_an_empty_episode(qtbot):
    window = _build_window(qtbot)

    script_tab = window.episode_pages.get_current_script_tab()
    assert window.episode_pages.count() == 1
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert not window.project_controller.has_unsaved_changes()


def test_imported_scripts_become_episodes_with_shared_characters(qtbot, tmp_path: Path):
    window = _build_window(qtbot)

    _import_two_episodes(qtbot, window, tmp_path)

    assert [window.episode_pages.get_episode_title(index) for index in range(2)] == ["Episode 1", "Episode 2"]
    characters_model = window.characters_tab.characters_model
    rows_by_name = {characters_model.get_character(row).name: row for row in range(characters_model.rowCount())}
    neli_appearances = characters_model.get_appearances(rows_by_name["NELI"])
    assert [appearance.episode_title for appearance in neli_appearances] == ["Episode 1", "Episode 2"]


def test_tools_speech_to_text_and_a_rush_link_open_the_speech_dialog(qtbot):
    window = _build_window(qtbot)

    window.menus.rush_analysis_action.trigger()
    assert window.rush_analysis_dialog.isVisible()

    window.rush_analysis_dialog.close()
    window.episode_pages.get_current_episode_page().rushes_tab.speech_settings_requested.emit()
    assert window.rush_analysis_dialog.isVisible()


def test_new_episodes_and_removing_one(qtbot, monkeypatch):
    window = _build_window(qtbot)

    window.menus.new_episode_action.trigger()
    assert [window.episode_pages.get_episode_title(index) for index in range(2)] == ["Episode 1", "Episode 2"]
    qtbot.keyClicks(window.episode_pages.get_current_script_tab().script_editor, "Texte")
    qtbot.waitUntil(lambda: not window.episode_pages.get_current_script_tab().is_empty())
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.menus.close_episode_action.trigger()

    assert window.episode_pages.count() == 1


def test_the_sidebar_shows_episodes_and_follows_the_shown_page(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    second_episode_id = window.episode_pages.get_script_tab(1).get_episode().episode_id
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id

    window.show_page(build_episode_page_key(first_episode_id))
    window.characters_tab.episode_line_requested.emit(second_episode_id, 0)

    assert window.pages_stack.currentWidget() is window.episode_pages
    assert window.episode_pages.get_current_script_tab().get_episode().episode_id == second_episode_id
    assert window.sidebar.currentIndex().data() == "Episode 2"
    window.sidebar.episode_renamed.emit(second_episode_id, "Le retour")
    assert window.episode_pages.get_episode_title(1) == "Le retour"
    window.sidebar.episodes_reordered.emit([second_episode_id, first_episode_id])
    assert [episode.title for episode in window.project_controller.get_project().episodes] == ["Le retour", "Episode 1"]


def test_the_logo_follows_the_width_of_the_tree(qtbot):
    window = _build_window(qtbot)
    window.resize(1200, 1400)  # tall enough: the logo's height is not capped (a third of the window)
    window.show()
    qtbot.waitExposed(window)
    splitter = window.centralWidget()
    splitter.setSizes([260, 940])
    qtbot.waitUntil(lambda: window.sidebar_panel.logo_label.get_shown_size().width() == 260)
    splitter.setSizes([180, 1020])
    qtbot.waitUntil(lambda: window.sidebar_panel.logo_label.get_shown_size().width() == 180)


def test_the_project_tree_toggles_from_the_view_menu_and_its_key_outside_text_editing(qtbot):
    window = _build_window(qtbot)
    window.show()
    qtbot.waitExposed(window)
    assert window.sidebar.isVisible()

    logo_label = window.sidebar_panel.logo_label
    assert logo_label.isVisible() and logo_label.y() < window.sidebar.y()  # the logo above the tree

    window.menus.toggle_project_tree_action.trigger()
    assert not window.sidebar.isVisible() and not logo_label.isVisible()  # hidden with the tree

    with qtbot.waitActive(window):
        window.activateWindow()
    window.show_page(ACTORS_PAGE_KEY)
    actors_button = window.actors_page.add_actor_button
    actors_button.setFocus()
    qtbot.keyClick(actors_button, Qt.Key.Key_T)
    assert window.sidebar.isVisible()
    assert window.menus.toggle_project_tree_action.isChecked()

    window.show_page(build_episode_page_key(window.episode_pages.get_current_script_tab().get_episode().episode_id))
    script_editor = window.episode_pages.get_current_script_tab().script_editor
    script_editor.setFocus()
    qtbot.keyClick(script_editor, Qt.Key.Key_T)
    assert window.sidebar.isVisible()


def test_the_window_title_names_the_project_and_the_shown_page(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id
    second_episode_id = window.episode_pages.get_script_tab(1).get_episode().episode_id

    window.show_page(build_episode_page_key(first_episode_id))
    assert window.windowTitle().endswith(" — Episode 1 — Easy Saga MP3 Creator")
    assert window.windowTitle().startswith("Untitled project")

    window.characters_tab.episode_line_requested.emit(second_episode_id, 0)
    assert window.windowTitle().endswith(" — Episode 2 — Easy Saga MP3 Creator")
    window.sidebar.episode_renamed.emit(second_episode_id, "Le retour")
    assert window.windowTitle().endswith(" — Le retour — Easy Saga MP3 Creator")

    window.show_page(CHARACTERS_PAGE_KEY)
    assert window.windowTitle().endswith(" — Characters — Easy Saga MP3 Creator")


def test_the_c_key_toggles_the_navigator_outside_text_editing(qtbot):
    window = _build_window(qtbot)
    window.show()
    with qtbot.waitActive(window):
        window.activateWindow()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(True)

    script_tab.navigator_button.setFocus()
    qtbot.keyClick(script_tab.navigator_button, Qt.Key.Key_C)
    assert not script_tab.is_navigator_shown()
    assert not window.menus.toggle_navigator_action.isChecked()

    script_tab.script_editor.setFocus()
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_C)
    assert not script_tab.is_navigator_shown()  # typed as a letter

    window.menus.toggle_navigator_action.trigger()
    assert script_tab.is_navigator_shown()


def test_view_show_scenes_toggles_the_scenes_and_shows_a_hidden_navigator(qtbot):
    window = _build_window(qtbot)
    window.show()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(False)

    window.menus.toggle_scenes_action.trigger()
    assert script_tab.is_navigator_shown() and script_tab.navigator.is_scenes_shown()
    assert window.menus.toggle_scenes_action.isChecked()

    window.menus.toggle_scenes_action.trigger()
    assert script_tab.is_navigator_shown() and not script_tab.navigator.is_scenes_shown()
    assert not window.menus.toggle_scenes_action.isChecked()
    assert window.menus.toggle_scenes_action.shortcut().toString() == "S"


def test_highlight_colors_of_the_settings_reach_every_episode(qtbot):
    window = _build_window(qtbot)
    script_tab = window.episode_pages.get_current_script_tab()

    script_tab.character_panel.highlight_settings_requested.emit()  # right-click ▸ Highlight colors…
    assert window.settings_dialog.isVisible()
    assert window.settings_dialog.settings_tabs.currentIndex() == HIGHLIGHT_TAB_INDEX
    highlight_page = window.settings_dialog.highlight_colors_page
    highlight_page.add_button.click()

    assert len(load_slot_colors()) == 11
    assert script_tab.character_panel.get_slot_colors() == highlight_page.get_slot_colors()
    highlight_page.remove_slot(0)
    assert script_tab.character_panel.get_slot_colors()[0] == DEFAULT_SLOT_COLORS[1]
    highlight_page.reset_button.click()
    assert load_slot_colors() == list(DEFAULT_SLOT_COLORS)


def test_toggling_the_navigator_from_another_tab_goes_to_the_script_tab(qtbot):
    window = _build_window(qtbot)
    window.show()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(False)
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].setEnabled(True)
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()

    window.menus.toggle_navigator_action.trigger()

    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.navigator.isVisible()


def test_the_pages_never_block_widening_the_project_tree(qtbot):
    window = _build_window(qtbot)

    assert window.pages_stack.minimumSizeHint().width() < 600


def test_sound_library_is_in_the_view_menu_settings_in_file_and_there_is_no_application_menu(qtbot):
    window = _build_window(qtbot)
    menus = window.menus

    assert [menu_action.text() for menu_action in window.menuBar().actions()] == [
        "&File",
        "&Go",
        "&Language",
        "&View",
        "&Tools",
        "&Help",
    ]
    assert menus.view_menu.actions()[0] is menus.sound_library_action
    assert menus.sound_library_action.text() == "Sound library…"
    assert menus.settings_action in menus.file_menu.actions()
    assert not menus.settings_action.shortcut().isEmpty()  # Ctrl+, where the system has no Settings key

    menus.sound_library_action.trigger()
    assert window.sound_library_window.isVisible()
    window.sound_library_window.close()
