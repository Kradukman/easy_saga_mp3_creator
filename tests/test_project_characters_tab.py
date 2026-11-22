"""The project's Characters page: the saga's characters, similar names across episodes, recording setups,
opening a line in its episode."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from easy_saga.ui.main_window import MainWindow
from easy_saga.ui.navigation.navigation_layout import (
    CHARACTERS_PAGE_KEY,
)
from main_window_fixtures import (
    SETUP_SCRIPT_TEXT,
    _build_window,
    _import_two_episodes,
    _import_typo_episodes,
)


def test_opening_an_episode_from_the_characters_tab(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    second_episode_id = window.episode_pages.get_script_tab(1).get_episode().episode_id
    window.episode_pages.setCurrentIndex(0)

    window.characters_tab.episode_character_requested.emit(second_episode_id, "KERGAN")

    script_tab = window.episode_pages.get_current_script_tab()
    assert script_tab.get_episode().episode_id == second_episode_id
    assert script_tab.view_pages.currentWidget() is script_tab.character_overview
    lines_model = script_tab.character_overview.character_lines_table.model()
    assert lines_model.rowCount() == 3


def test_the_characters_tab_proposes_typos_across_episodes_and_remembers_different(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_typo_episodes(qtbot, window, tmp_path)
    tab_panel = window.characters_tab.similar_names_panel
    tab_pair = tab_panel.get_similar_pairs()[0]
    assert (tab_pair.first_name, tab_pair.second_name) == ("Coquelicod", "Coquelicot")

    tab_panel.pair_dismissed.emit("Coquelicod", "Coquelicot")

    qtbot.waitUntil(lambda: tab_panel.pair_count() == 0)
    second_panel = window.episode_pages.get_script_tab(1).character_overview.similar_names_panel
    assert not any(pair.second_name == "Coquelicot" for pair in second_panel.get_similar_pairs())
    assert window.project_controller.get_project().dismissed_similar_pairs == (("Coquelicod", "Coquelicot"),)


def test_same_character_in_the_characters_tab_merges_the_global_characters(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_typo_episodes(qtbot, window, tmp_path)
    tab_panel = window.characters_tab.similar_names_panel
    window.show_page(CHARACTERS_PAGE_KEY)
    window.show()
    tab_panel.focus_first_pair()

    qtbot.keyClick(tab_panel.focusWidget(), Qt.Key.Key_Return)

    character_names = [character.name for character in window.project_controller.get_characters()]
    assert "Coquelicot" not in character_names and "Coquelicod" in character_names


def _select_character_in_tab(window: MainWindow, character_name: str) -> None:
    characters_tab = window.characters_tab
    characters_model = characters_tab.characters_model
    character_row = next(
        row for row in range(characters_model.rowCount()) if characters_model.get_character(row).name == character_name
    )
    proxy_index = characters_tab.filter_model.mapFromSource(characters_model.index(character_row, 0))
    characters_tab.characters_tree.setCurrentIndex(proxy_index)


def test_recording_setups_are_proposed_confirmed_and_nested_in_the_character(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Episode 1.txt"
    script_path.write_text(SETUP_SCRIPT_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 2)
    window.show_page(CHARACTERS_PAGE_KEY)
    window.show()
    detail_panel = window.characters_tab.detail_panel

    _select_character_in_tab(window, "Jerefa")

    assert detail_panel.lines_model.rowCount() == 5
    setup_panel = detail_panel.setup_panel
    assert setup_panel.suggestion_count() == 2  # VO (2 lines), essoufflee (2 lines)
    setup_panel.focus_first_suggestion()
    qtbot.keyClick(setup_panel.focusWidget(), Qt.Key.Key_Return)  # "VO" is a setup

    jerefa = next(character for character in window.project_controller.get_characters() if character.name == "Jerefa")
    assert [setup.name for setup in jerefa.recording_setups] == ["VO"]
    characters_model = window.characters_tab.characters_model
    jerefa_index = characters_model.index(characters_model.find_character_row(jerefa.character_id), 0)
    setup_rows = [
        (characters_model.index(row, 0, jerefa_index).data(), characters_model.index(row, 3, jerefa_index).data())
        for row in range(characters_model.rowCount(jerefa_index))
    ]
    assert setup_rows == [("(normal voice)", 3), ("VO", 2)]
    assert setup_panel.suggestion_count() == 1  # the next suggestion has the focus
    qtbot.keyClick(setup_panel.focusWidget(), Qt.Key.Key_Down)  # stays on the only row
    focused_row_buttons = setup_panel.focusWidget().findChildren(QPushButton)
    staging_button = next(button for button in focused_row_buttons if button.text() == "Not a setup")
    staging_button.click()

    assert setup_panel.suggestion_count() == 0
    vo_setup_index = window.characters_tab.filter_model.mapFromSource(characters_model.index(1, 0, jerefa_index))
    window.characters_tab.characters_tree.setCurrentIndex(vo_setup_index)
    assert detail_panel.lines_model.rowCount() == 2  # only the VO lines


def test_double_clicking_a_character_line_opens_it_in_its_episode(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Episode 1.txt"
    script_path.write_text(SETUP_SCRIPT_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 2)
    window.show_page(CHARACTERS_PAGE_KEY)
    _select_character_in_tab(window, "Olrich")
    lines_table = window.characters_tab.detail_panel.lines_table

    lines_table.activated.emit(lines_table.model().index(1, 0))

    script_tab = window.episode_pages.get_current_script_tab()
    assert window.pages_stack.currentWidget() is window.episode_pages
    cue_block = script_tab.script_editor.textCursor().block()
    assert (cue_block.text(), cue_block.next().text()) == ("Olrich", "Ca va ?")  # the cue of the chosen line
