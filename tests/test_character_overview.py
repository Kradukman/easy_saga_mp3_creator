"""An episode's Characters view (Script ▸ Characters): its characters, setups, shared and group lines."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.character_menu import add_same_character_menu
from easy_saga.ui.episode.script.script_tab import ScriptTab
from main_window_fixtures import (
    SETUP_SCRIPT_TEXT,
    _build_window,
)
from script_tab_fixtures import (
    _find_menu_action,
    _list_cue_texts,
    _open_characters_script,
    _open_script_with_scenes,
)


def test_recording_setups_in_the_characters_view_of_an_episode(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Episode 1.txt"
    script_path.write_text(SETUP_SCRIPT_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    overview = script_tab.character_overview
    qtbot.waitUntil(lambda: overview.recording_setup_panel.suggestion_count() == 2)
    window.show()
    script_tab.view_selector.view_buttons["character"].click()

    overview.recording_setup_panel.focus_first_suggestion()
    qtbot.keyClick(overview.recording_setup_panel.focusWidget(), Qt.Key.Key_Return)  # "Jerefa — VO" is a setup

    stats_model = overview.character_stats_model
    jerefa_row = next(row for row in range(stats_model.rowCount()) if stats_model.get_character_name(row) == "Jerefa")
    jerefa_index = stats_model.index(jerefa_row, 0)
    qtbot.waitUntil(lambda: stats_model.rowCount(jerefa_index) == 2)
    setup_rows = [
        (stats_model.index(row, 0, jerefa_index).data(), stats_model.index(row, 1, jerefa_index).data())
        for row in range(stats_model.rowCount(jerefa_index))
    ]
    assert setup_rows == [("(normal voice)", 3), ("VO", 2)]
    vo_proxy_index = overview.characters_tree.model().mapFromSource(stats_model.index(1, 0, jerefa_index))
    overview.characters_tree.setCurrentIndex(vo_proxy_index)
    lines_model = overview.character_lines_table.model()
    shown_lines = [
        (lines_model.index(row, 2).data(), lines_model.index(row, 3).data()) for row in range(lines_model.rowCount())
    ]
    assert shown_lines == [("VO", "VO"), ("VO", "Bienvenue."), ("VO", "VO"), ("VO", "Encore moi.")]
    global_jerefa = next(
        character for character in window.project_controller.get_characters() if character.name == "Jerefa"
    )
    assert [setup.name for setup in global_jerefa.recording_setups] == ["VO"]


def _character_lines_of(script_tab: ScriptTab, character_name: str) -> list[str]:
    character_overview = script_tab.character_overview
    for row in range(character_overview.characters_tree.model().rowCount()):
        if character_overview.characters_tree.model().index(row, 0).data() == character_name:
            character_overview.select_character(row)
            lines_model = character_overview.character_lines_table.model()
            return [lines_model.index(line_row, 3).data() for line_row in range(lines_model.rowCount())]
    raise AssertionError(f"{character_name} is not in the characters table")


def test_merge_similar_names_from_the_characters_view(qtbot, tmp_path: Path):
    script_tab = _open_characters_script(qtbot, tmp_path)
    characters_button = script_tab.view_selector.view_buttons["character"]
    assert characters_button.text() == "Characters (6)"
    assert script_tab.character_overview.similar_names_panel.pair_count() == 1

    script_tab.character_overview.similar_names_panel.merge_requested.emit("Coquelicot", "Coquelicod")

    assert characters_button.text() == "Characters (5)"
    assert "Toujours." in _character_lines_of(script_tab, "Coquelicod")
    assert "Coquelicot" not in _list_cue_texts(script_tab)  # the script is rewritten
    script_tab.script_editor.undo()  # Cmd+Z in the script
    script_tab.flush_pending_edits()
    assert characters_button.text() == "Characters (6)"


def test_split_shared_lines_and_choose_group_speakers(qtbot, tmp_path: Path):
    script_tab = _open_characters_script(qtbot, tmp_path)
    character_overview = script_tab.character_overview

    character_overview.shared_lines_panel.split_requested.emit("Joe + Lala", ("Joe", "Lala"))
    tous_line_index = 11
    character_overview.group_lines_panel.line_speakers_chosen.emit([tous_line_index], ("Joe", "Lala"))

    for character_name in ("Joe", "Lala"):
        character_lines = _character_lines_of(script_tab, character_name)
        assert "Oh no, not that !" in character_lines
        assert "Hourra !" in character_lines
    assert character_overview.group_lines_panel.line_count() == 0


def test_rows_of_the_dialog_tab_are_re_assigned_to_another_character(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    context_menu = QMenu()

    script_tab.character_actions.add_actions_for_rows(context_menu, [1, 3])  # Tyfus's two lines

    assert _find_menu_action(context_menu, "Rename Tyfus…") is not None
    _find_menu_action(_find_menu_action(context_menu, "Re-assign to (2)").menu(), "Thuna").trigger()
    assert "Tyfus" not in _list_cue_texts(script_tab)


def test_same_character_as_asks_the_window_to_merge_from_the_script_and_the_characters_tab(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    context_menu = QMenu()
    script_tab.character_actions.add_actions_for_rows(context_menu, [1, 3])  # Tyfus's two lines
    same_character_menu = _find_menu_action(context_menu, "Tyfus is the same character as").menu()
    assert "Tyfus" not in [action.text() for action in same_character_menu.actions()]

    with qtbot.waitSignal(script_tab.character_rename_typed) as merge_signal:
        _find_menu_action(same_character_menu, "Thuna").trigger()
    assert merge_signal.args == ["Tyfus", "Thuna"]  # renamed to the kept name: the window asks, then merges

    overview_menu = QMenu()
    add_same_character_menu(
        overview_menu,
        "Tyfus",
        script_tab.get_character_names(),
        script_tab.character_overview.character_rename_typed.emit,
    )
    with qtbot.waitSignal(script_tab.character_rename_typed) as overview_signal:
        _find_menu_action(overview_menu, "Thuna").trigger()
    assert overview_signal.args == ["Tyfus", "Thuna"]


def test_dragging_a_character_onto_another_in_the_characters_tab_asks_to_merge(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    shown_model = script_tab.character_overview.characters_tree.model()  # sorted: through the proxy
    names_by_row = {row: shown_model.index(row, 0).data() for row in range(shown_model.rowCount())}
    dragged_row, target_row = 0, 1
    dragged_data = shown_model.mimeData([shown_model.index(dragged_row, 0)])
    target_index = shown_model.index(target_row, 0)
    assert not shown_model.canDropMimeData(
        dragged_data, Qt.DropAction.MoveAction, -1, -1, shown_model.index(dragged_row, 0)
    )  # not onto itself

    with qtbot.waitSignal(script_tab.character_rename_typed) as merge_signal:
        shown_model.dropMimeData(dragged_data, Qt.DropAction.MoveAction, -1, -1, target_index)

    assert merge_signal.args == [names_by_row[dragged_row], names_by_row[target_row]]


def test_lines_dragged_onto_another_character_in_the_characters_tab_are_re_assigned(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    overview = script_tab.character_overview
    overview.select_character_named("Tyfus")
    lines_model = overview.character_lines_table.model()
    assert lines_model.rowCount() == 2
    dragged_data = lines_model.mimeData([lines_model.index(row, 0) for row in range(lines_model.rowCount())])
    characters_model = overview.characters_tree.model()
    thuna_index = next(
        characters_model.index(row, 0)
        for row in range(characters_model.rowCount())
        if characters_model.index(row, 0).data() == "Thuna"
    )
    assert characters_model.canDropMimeData(dragged_data, Qt.DropAction.CopyAction, -1, -1, thuna_index)

    characters_model.dropMimeData(dragged_data, Qt.DropAction.CopyAction, -1, -1, thuna_index)

    assert "Tyfus" not in _list_cue_texts(script_tab)


def test_the_characters_tab_keeps_the_renamed_character_selected(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    overview = script_tab.character_overview
    overview.select_character_named("Tyfus")
    assert overview.character_lines_table.model().rowCount() == 2

    script_tab.rename_character("Tyfus", "Tyfius")

    assert overview.get_current_character_name() == "Tyfius"
    assert overview.character_lines_table.model().rowCount() == 2
    script_tab._show_corrected_script()  # any other refresh keeps it too
    assert overview.get_current_character_name() == "Tyfius"
    assert overview.character_lines_table.model().rowCount() == 2


def test_a_name_typed_in_the_characters_table_asks_to_rename_the_character(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    characters_tree = script_tab.character_overview.characters_tree
    tyfus_index = next(
        characters_tree.model().index(row, 0)
        for row in range(characters_tree.model().rowCount())
        if characters_tree.model().index(row, 0).data() == "Tyfus"
    )
    assert characters_tree.model().flags(tyfus_index) & Qt.ItemFlag.ItemIsEditable

    with qtbot.waitSignal(script_tab.character_rename_typed) as rename_signal:
        characters_tree.model().setData(tyfus_index, "Tyfius")

    assert rename_signal.args == ["Tyfus", "Tyfius"]


def test_a_click_on_a_dialog_rows_character_re_assigns_only_that_line(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()
    dialog_table = script_tab.occurrence_table
    table_model = dialog_table.model()

    def find_second_tyfus_cell(column: int):
        tyfus_rows = [row for row in range(table_model.rowCount()) if table_model.index(row, 1).data() == "Tyfus"]
        return table_model.index(tyfus_rows[1], column)

    with qtbot.waitSignal(dialog_table.line_activated):
        dialog_table.activated.emit(find_second_tyfus_cell(3))  # double-click on the dialog: jump to the script
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()  # the rows are built again
    character_index = find_second_tyfus_cell(1)
    with qtbot.assertNotEmitted(dialog_table.line_activated):
        dialog_table.activated.emit(character_index)  # on the name: its list, not the script
    dialog_table.clicked.emit(character_index)  # a click on the name: Re-assign to ▸ the characters
    reassign_list = dialog_table.behavior.choice_menu
    reassign_texts = [action.text() for action in reassign_list.actions()]
    assert "Thuna" in reassign_texts and reassign_texts[-1] == "New character…"
    next(action for action in reassign_list.actions() if action.text() == "Thuna").trigger()

    assert _list_cue_texts(script_tab)[:3] == ["Tyfus", "Thuna", "Thuna"]


def test_the_characters_tab_searches_characters_and_lines_apart(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    overview = script_tab.character_overview
    overview.select_character_named("Thuna")

    overview.lines_search_field.setText("réplique 1")
    overview.character_search_field.setText("thu")

    assert overview.characters_tree.model().rowCount() == 1
    assert overview.character_lines_table.model().rowCount() == 11  # Réplique 1 and 10…19


def test_the_navigator_offers_the_same_character_actions_as_every_menu(qtbot, tmp_path: Path):
    """Rename / X is the same character as ▸ / Export: the navigator had no merge."""
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    panel = script_tab.character_panel

    context_menu = panel.build_context_menu("Thuna")

    texts = [action.text() for action in context_menu.actions() if not action.isSeparator()]
    assert texts[:3] == ["Rename Thuna…", "Thuna is the same character as", "Export the lines of Thuna…"]
    same_character_menu = context_menu.actions()[1].menu()
    with qtbot.waitSignal(panel.character_rename_typed) as merge_signal:
        next(action for action in same_character_menu.actions() if action.text() == "Tyfus").trigger()
    assert merge_signal.args == ["Thuna", "Tyfus"]
