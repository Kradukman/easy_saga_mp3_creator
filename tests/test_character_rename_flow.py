"""Renaming and merging characters across the episodes, and undoing it."""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QAbstractItemView, QInputDialog, QMessageBox

from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.main_window import MainWindow
from easy_saga.ui.navigation.navigation_layout import (
    CHARACTERS_PAGE_KEY,
)
from main_window_fixtures import (
    _build_window,
    _import_two_episodes,
    _import_typo_episodes,
)


def test_a_merge_made_in_one_episode_rewrites_every_episode(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_typo_episodes(qtbot, window, tmp_path)
    first_overview = window.episode_pages.get_script_tab(0).character_overview

    first_overview.similar_names_panel.merge_requested.emit("Coquelicot", "Coquelicod")

    for episode_index in range(2):
        assert "Coquelicot" not in _list_episode_cue_texts(window, episode_index)
    assert "Coquelicod" in _list_episode_cue_texts(window, 1)
    character_names = [character.name for character in window.project_controller.get_characters()]
    assert "Coquelicot" not in character_names and "Coquelicod" in character_names


def test_merging_on_the_characters_page_rewrites_the_scripts(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    ids_by_name = {character.name: character.character_id for character in window.project_controller.get_characters()}

    window.project_controller.merge_characters(ids_by_name["NELI"], ids_by_name["JOE"])

    assert set(_list_episode_cue_texts(window, 0)) == {"NELI"}


def _list_episode_cue_texts(window: MainWindow, episode_index: int) -> list[str]:
    script_tab = window.episode_pages.get_script_tab(episode_index)
    return [
        element.text
        for element in script_tab.list_current_elements()
        if element.element_type == ScriptElementType.CHARACTER
    ]


def test_renaming_a_character_rewrites_every_episode_and_keeps_the_character(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    neli_id = next(
        character.character_id for character in window.project_controller.get_characters() if character.name == "NELI"
    )
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Nelia", True))

    window.episode_pages.get_current_script_tab().character_panel.character_rename_requested.emit("NELI")

    assert _list_episode_cue_texts(window, 0)[:2] == ["NELIA", "JOE"]
    assert _list_episode_cue_texts(window, 1)[:2] == ["NELIA", "KERGAN"]
    nelia = next(character for character in window.project_controller.get_characters() if character.name == "Nelia")
    assert nelia.character_id == neli_id


def test_renaming_onto_another_character_asks_before_merging(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    answers = []
    # The window asks again when it closes at the end of the test: no answer queued means Discard.
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: answers.pop(0) if answers else QMessageBox.StandardButton.Discard
    )

    answers.append(QMessageBox.StandardButton.No)
    window.rename_character("Joe", "Kergan")
    assert _list_episode_cue_texts(window, 0)[:2] == ["NELI", "JOE"]

    answers.append(QMessageBox.StandardButton.Yes)
    window.rename_character("Joe", "Kergan")
    assert _list_episode_cue_texts(window, 0)[:2] == ["NELI", "KERGAN"]
    assert sorted(character.name for character in window.project_controller.get_characters()) == ["KERGAN", "NELI"]


def test_the_rename_shortcut_renames_the_character_under_the_focus(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    window.show()
    _import_two_episodes(qtbot, window, tmp_path)
    character_list = window.episode_pages.get_current_script_tab().character_panel.character_list
    character_list.setFocus()
    character_list.setCurrentRow(0)
    asked_names = []
    monkeypatch.setattr(
        QInputDialog, "getText", lambda _parent, _title, label, **kwargs: (asked_names.append(label), ("", False))[1]
    )

    window.menus.rename_character_action.trigger()

    assert asked_names == [f"New name of {character_list.item(0).text()}, in every episode:"]


def test_the_rename_shortcut_edits_the_name_in_place_in_the_characters_tables(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    window.show()
    _import_two_episodes(qtbot, window, tmp_path)
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *args, **kwargs: pytest.fail("no dialog where names are edited")
    )
    window.show_page(CHARACTERS_PAGE_KEY)
    characters_tree = window.characters_tab.characters_tree
    characters_tree.setFocus()
    characters_tree.setCurrentIndex(characters_tree.model().index(0, 2))  # another column of the row

    window.menus.rename_character_action.trigger()

    assert characters_tree.state() == QAbstractItemView.State.EditingState
    assert characters_tree.currentIndex().column() == 0


def test_renaming_a_character_rewrites_the_cues_of_a_character_merged_into_it(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    ids_by_name = {character.name: character.character_id for character in window.project_controller.get_characters()}
    window.project_controller.merge_characters(
        ids_by_name["NELI"], ids_by_name["JOE"]
    )  # Characters page: same character

    window.rename_character("NELI", "Nelia")

    assert set(_list_episode_cue_texts(window, 0)) == {"NELIA"}


def test_a_merged_name_typed_again_after_its_cues_are_gone_is_a_new_character(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    ids_by_name = {character.name: character.character_id for character in window.project_controller.get_characters()}
    window.project_controller.merge_characters(ids_by_name["NELI"], ids_by_name["JOE"])
    window.rename_character("NELI", "Nelia")  # the JOE cues become NELIA: no JOE written any more

    first_script_tab = window.episode_pages.get_script_tab(0)
    first_script_tab.reassign_cue_lines([1], "Joe")  # a dialog line: nothing changes
    assert _list_episode_cue_texts(window, 0)[:2] == ["NELIA", "NELIA"]
    first_script_tab.reassign_cue_lines([2], "Joe")  # the edited script: line 2 is the 2nd cue
    window.project_controller._sync_characters()

    joe = next(character for character in window.project_controller.get_characters() if character.name == "JOE")
    assert joe.character_id != ids_by_name["NELI"]


def test_renaming_a_character_to_its_own_name_rewrites_names_merged_before(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_script_tab = window.episode_pages.get_script_tab(0)
    # A merge recorded before merges rewrote the scripts: the JOE cues are still written.
    first_script_tab.corrections.change_character_decisions(CharacterDecisions().with_merge("JOE", "NELI"))
    assert "JOE" in _list_episode_cue_texts(window, 0)

    window.rename_character("NELI", "NELI")

    assert set(_list_episode_cue_texts(window, 0)) == {"NELI"}


def test_a_name_typed_in_the_characters_tab_renames_the_character_everywhere(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)

    window.episode_pages.get_script_tab(0).character_rename_typed.emit("NELI", "Nelia")

    assert _list_episode_cue_texts(window, 1)[:2] == ["NELIA", "KERGAN"]


def test_a_rename_across_episodes_can_be_undone_until_something_else_changes(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    cues_before = [_list_episode_cue_texts(window, 0), _list_episode_cue_texts(window, 1)]
    controller = window.project_controller

    window.rename_character("NELI", "Nelia")
    assert "NELIA" in _list_episode_cue_texts(window, 0)
    assert controller.get_undoable_rename() == ("NELI", "Nelia")

    assert controller.undo_rename()
    assert [_list_episode_cue_texts(window, 0), _list_episode_cue_texts(window, 1)] == cues_before
    assert "NELI" in [character.name for character in controller.get_characters()]
    assert controller.get_undoable_rename() is None  # once

    window.rename_character("NELI", "Nelia")
    window.episode_pages.get_script_tab(1).rename_character("KERGAN", "Kerg")  # another change, in one episode
    assert controller.get_undoable_rename() is None
    assert not controller.undo_rename()
    assert "NELIA" in _list_episode_cue_texts(window, 0)


def test_the_status_bar_and_the_tools_menu_undo_a_merge(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    window.show()
    _import_two_episodes(qtbot, window, tmp_path)
    ids_by_name = {character.name: character.character_id for character in window.project_controller.get_characters()}
    undo_action = window.menus.undo_rename_action

    window.project_controller.merge_characters(ids_by_name["NELI"], ids_by_name["JOE"])  # Characters page
    undo_link = window.rename_flow._undo_link_label
    assert undo_link.isVisible() and "JOE → NELI" in undo_link.text()
    window.menus.tools_menu.aboutToShow.emit()
    assert undo_action.isEnabled() and undo_action.text() == "Undo the rename of JOE"

    undo_link.linkActivated.emit("undo")

    assert "JOE" in _list_episode_cue_texts(window, 0) and not undo_link.isVisible()
    window.menus.tools_menu.aboutToShow.emit()
    assert not undo_action.isEnabled()
