"""The Script tab's navigator: scenes and characters beside the text, shown or hidden, searched, clicked to go there."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QLabel

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW
from script_tab_fixtures import (
    _open_script_with_scenes,
    _select_characters,
)


def test_clicking_a_scene_scrolls_the_script(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    scene_list = script_tab.scene_panel.scene_list

    scene_list.itemClicked.emit(scene_list.item(1))

    assert script_tab.script_text_view.textCursor().block().blockNumber() == 6
    assert script_tab.script_text_view.textCursor().selectedText() == "SEQUENCE 02"


def test_navigator_toggle_hides_and_shows_it(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    panel_button = script_tab.navigator_button

    panel_button.click()
    assert not script_tab.scene_panel.isVisible()
    panel_button.click()
    assert script_tab.scene_panel.isVisible()


def test_the_scene_panel_has_no_title(qtbot):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    label_texts = [label.text() for label in script_tab.scene_panel.area_body.findChildren(QLabel)]
    assert label_texts == ["No scenes detected"]  # only the empty-list hint: no title but the area's bar


def test_right_click_hide_scenes_hides_only_the_scenes_and_show_scenes_brings_them_back(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    script_tab.set_navigator_shown(True)
    assert script_tab.scene_panel.isVisible()

    assert script_tab.scene_panel.hide_action in script_tab.scene_panel.actions()
    script_tab.scene_panel.hide_action.trigger()
    assert not script_tab.scene_panel.isVisible()
    assert script_tab.character_panel.isVisible() and script_tab.navigator_button.isChecked()
    assert not script_tab.character_panel.show_scenes_action.isChecked()

    script_tab.character_panel.show_scenes_action.trigger()
    assert script_tab.scene_panel.isVisible() and script_tab.navigator.is_scenes_shown()


def test_the_scenes_choice_is_shared_by_the_episodes(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    script_tab.set_navigator_shown(True)
    script_tab.scene_panel.hide_action.trigger()

    other_script_tab = _open_script_with_scenes(qtbot, tmp_path)
    other_script_tab.show()
    other_script_tab.set_navigator_shown(True)
    assert not other_script_tab.scene_panel.isVisible()


def test_the_navigator_lists_the_characters_below_the_scenes(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)

    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]
    assert script_tab.navigator.parts_splitter.widget(0) is script_tab.scene_panel.home
    assert script_tab.navigator.parts_splitter.widget(1) is script_tab.character_panel.home


def test_the_navigator_toggle_hides_the_scenes_and_the_characters(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    script_tab.set_navigator_shown(True)
    assert script_tab.navigator.isVisible()

    script_tab.character_panel.hide_action.trigger()

    assert not script_tab.navigator.isVisible()
    assert not script_tab.navigator_button.isChecked()


def test_clicking_a_character_name_walks_through_its_lines(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # original text: block n is line n
    script_tab.show()
    character_list = script_tab.character_panel.character_list
    tyfus_item = character_list.findItems("Tyfus", Qt.MatchFlag.MatchExactly)[0]
    tyfus_item.setSelected(True)
    character_list.setFocus()
    qtbot.waitUntil(character_list.hasFocus, timeout=5000)

    visited_lines = []
    for _click in range(3):
        script_tab.character_panel.character_list.itemClicked.emit(tyfus_item)
        visited_lines.append(script_tab.script_text_view.textCursor().blockNumber())

    assert visited_lines == [1, 3, 1]
    assert character_list.hasFocus()  # the list keeps the focus: click on and on


def _assert_cursor_line_in_the_top_third(text_widget) -> None:
    cursor_top = text_widget.cursorRect().top()
    third_height = text_widget.viewport().height() // 3
    assert abs(cursor_top - third_height) <= text_widget.fontMetrics().lineSpacing() * 2


def test_a_character_jump_puts_the_line_in_the_top_third(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # original text: block n is line n
    script_tab.show()
    text_view = script_tab.script_text_view
    text_view.setTextCursor(QTextCursor(text_view.document().findBlockByNumber(30)))
    thuna_item = script_tab.character_panel.character_list.findItems("Thuna", Qt.MatchFlag.MatchExactly)[0]
    thuna_item.setSelected(True)

    script_tab.character_panel.character_list.itemClicked.emit(thuna_item)

    assert text_view.textCursor().blockNumber() == 31
    _assert_cursor_line_in_the_top_third(text_view)
    script_tab.show_original_action.trigger()  # the read view: the editor
    script_tab.script_editor.go_to_element(30)
    script_tab.character_panel.character_list.itemClicked.emit(thuna_item)
    _assert_cursor_line_in_the_top_third(script_tab.script_editor)


def test_the_navigator_and_its_toggle_only_show_on_the_script_tab(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # Show original: the Script tab
    script_tab.show()
    script_tab.set_navigator_shown(True)
    assert script_tab.navigator.isVisible() and script_tab.navigator_button.isVisible()
    assert not script_tab.editor_toolbar.isVisible()  # the original text has no editor toolbar

    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()

    assert not script_tab.navigator.isVisible()
    assert not script_tab.script_tools_row.isVisible()
    assert script_tab.is_navigator_shown()  # the choice is kept for the Script tab
    script_tab.view_selector.view_buttons[SCRIPT_VIEW].click()
    assert script_tab.navigator.isVisible() and script_tab.navigator_button.isVisible()


def test_the_navigator_searches_a_scene(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    scene_list = script_tab.scene_panel.scene_list

    script_tab.scene_panel.scene_search_field.setText("02")

    assert [scene_list.item(row).isHidden() for row in range(scene_list.count())] == [True, False]


def test_the_navigator_searches_a_character_and_keeps_the_highlight(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    character_panel = script_tab.character_panel
    character_list = character_panel.character_list
    _select_characters(script_tab, ["Tyfus"])

    character_panel.character_search_field.setText("thu")

    assert [character_list.item(row).isHidden() for row in range(character_list.count())] == [
        False,
        True,
    ]  # Thuna, Tyfus
    assert character_panel.get_highlight_colors() == {"Tyfus": DEFAULT_SLOT_COLORS[0]}
