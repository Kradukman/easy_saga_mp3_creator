"""Picks: cue lines chosen with Shift+Cmd-click, drawn and acted on alone, over the selection."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QInputDialog, QMenu

from script_tab_fixtures import (
    _find_menu_action,
    _list_cue_texts,
    _open_script_with_scenes,
)


def test_picked_cue_lines_are_drawn_and_renamed_alone(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # original text: line n is block n
    for cue_line_index in (1, 8, 4):  # Tyfus, the 2nd Thuna cue of scene 2, and a sound line (not a cue)
        script_tab.script_text_view.cue_pick_requested.emit(cue_line_index)
    assert script_tab.picks.list_line_indexes() == [1, 8]
    selection_color = script_tab.palette().highlight().color().name()
    picked_texts = [
        selection.cursor.selectedText()
        for selection in script_tab.script_text_view.extraSelections()
        if selection.format.background().color().name() == selection_color
    ]
    assert picked_texts == ["Tyfus", "Thuna"]
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Lala", True))
    context_menu = QMenu()
    script_tab.character_actions.add_actions_at_line(context_menu, 8)

    assert _find_menu_action(context_menu, "Rename these lines (2)…") is None
    reassign_actions = _find_menu_action(context_menu, "Re-assign to (2)").menu().actions()
    assert [action.text() for action in reassign_actions[:2]] == ["Thuna", "Tyfus"]
    assert reassign_actions[-2].isSeparator()
    reassign_actions[-1].trigger()  # New character…

    assert _list_cue_texts(script_tab)[:6] == ["Lala", "Thuna", "Tyfus", "Thuna", "Lala", "Thuna"]
    assert script_tab.picks.list_line_indexes() == []


def test_shift_click_selects_text_and_shift_cmd_click_picks_a_cue(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    script_tab.show_original_action.trigger()  # the read view: the editor
    editor = script_tab.script_editor
    element_blocks = editor.list_element_blocks()
    shift = Qt.KeyboardModifier.ShiftModifier

    def click(element_index: int, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
        block_rect = editor.cursorRect(QTextCursor(element_blocks[element_index]))
        qtbot.mouseClick(editor.viewport(), Qt.MouseButton.LeftButton, modifiers, block_rect.center())

    click(1)  # the 1st Tyfus cue (elements: SEQUENCE 01, Tyfus, dialog, Thuna, dialog…)
    click(4, shift)  # Thuna's dialog: a text selection from Tyfus to there
    assert editor.textCursor().hasSelection() and "Thuna" in editor.textCursor().selectedText()
    assert script_tab.picks.list_line_indexes() == []
    context_menu = QMenu()
    script_tab.character_actions.add_actions_at_line(context_menu, 1)
    assert _find_menu_action(context_menu, "Re-assign to (2)") is not None  # the cues inside the selection

    click(3, shift | Qt.KeyboardModifier.ControlModifier)  # Shift+Cmd (Shift+Ctrl): one cue
    assert script_tab.picks.list_line_indexes() == [2]
    click(3, shift | Qt.KeyboardModifier.ControlModifier)
    assert script_tab.picks.list_line_indexes() == []


def test_picks_win_over_the_selection_in_the_menu(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # Show original: line n is block n
    text_view = script_tab.script_text_view
    selection_cursor = QTextCursor(text_view.document().findBlockByNumber(1))
    selection_cursor.setPosition(
        text_view.document().findBlockByNumber(3).position() + 2, QTextCursor.MoveMode.KeepAnchor
    )
    text_view.setTextCursor(selection_cursor)

    context_menu = QMenu()
    script_tab.character_actions.add_actions_at_line(context_menu, 9)
    assert _find_menu_action(context_menu, "Re-assign to (3)") is not None  # Tyfus, Thuna, Tyfus

    text_view.cue_pick_requested.emit(8)
    picked_menu = QMenu()
    script_tab.character_actions.add_actions_at_line(picked_menu, 9)
    assert _find_menu_action(picked_menu, "Re-assign to (1)") is not None
