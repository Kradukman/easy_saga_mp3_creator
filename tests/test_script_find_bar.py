"""The Script tab's find bar: find, count and filter by line type, next / previous, replace, its floating panel."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from script_tab_fixtures import (
    _open_edit_script,
    _open_script_with_scenes,
)


def test_the_find_bar_finds_counts_and_filters_by_line_type(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # Show original
    script_tab.show()
    find_bar = script_tab.find_bar
    assert not find_bar.isVisible()  # on demand: the text keeps all its room

    script_tab.find_action.trigger()  # Cmd+F: the panel opens, ready to type
    assert find_bar.isVisible()
    find_bar.search_field.setText("thuna")
    assert find_bar.match_count_label.text() == "1 of 61"  # Ah oui + 60 répliques
    assert script_tab.script_text_view.textCursor().selectedText() == "Thuna"
    find_bar.go_to_previous_match()  # wraps to the last one
    assert find_bar.match_count_label.text() == "61 of 61"

    find_bar.search_field.setText("dormi")
    find_bar.type_combo.setCurrentIndex(find_bar.type_combo.findData(ScriptElementType.DIALOG))
    assert find_bar.get_match_count() == 1
    find_bar.type_combo.setCurrentIndex(find_bar.type_combo.findData(ScriptElementType.CHARACTER))
    assert find_bar.match_count_label.text() == "No results"

    script_tab.show_original_action.trigger()  # the editor (read view): the bar follows
    find_bar.search_field.setText("réplique")
    find_bar.type_combo.setCurrentIndex(find_bar.type_combo.findData(ScriptElementType.DIALOG))
    assert find_bar.get_match_count() == 60
    assert len(script_tab.script_editor.extraSelections()) == 60
    qtbot.keyClick(find_bar.search_field, Qt.Key.Key_Escape)  # Esc clears the search and closes the panel
    assert find_bar.search_field.text() == "" and script_tab.script_editor.extraSelections() == []
    assert not find_bar.isVisible()
    script_tab.find_action.trigger()
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()
    assert not find_bar.isVisible()  # only on the Script tab


def test_the_find_panel_floats_over_the_text_and_never_widens_it(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.resize(1000, 700)
    script_tab.show()

    script_tab.find_button.click()  # 🔍, like Cmd+F

    find_bar = script_tab.find_bar
    assert find_bar.isVisible() and find_bar.parentWidget() is script_tab.text_area.area_body
    assert script_tab.text_area.area_body.rect().contains(find_bar.geometry())
    assert find_bar.geometry().right() > script_tab.text_area.area_body.width() / 2  # top right
    assert script_tab.text_area.area_body.minimumSizeHint().width() < 400  # the navigator can take the room
    find_bar.close_button.click()
    assert not find_bar.isVisible()


def test_find_next_and_previous_keys_work_from_the_text(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.show()
    find_bar = script_tab.find_bar
    script_tab.find_action.trigger()
    find_bar.search_field.setText("thuna")
    with qtbot.waitActive(script_tab):
        script_tab.activateWindow()
    script_tab.script_text_view.setFocus()

    qtbot.keySequence(script_tab.script_text_view, QKeySequence.StandardKey.FindNext)
    assert find_bar.match_count_label.text() == "2 of 61"
    qtbot.keySequence(script_tab.script_text_view, QKeySequence.StandardKey.FindPrevious)
    assert find_bar.match_count_label.text() == "1 of 61"


def test_replace_one_match_then_all_of_one_line_type_in_one_undo_step(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)  # NELI / KERGAN, "Go." twice, "Vite !"
    script_tab.show()
    find_bar = script_tab.find_bar
    find_bar.replace_action.trigger()
    assert find_bar.replace_row.isVisible() and find_bar.replace_field.isEnabled()
    find_bar.search_field.setText("neli")
    find_bar.replace_field.setText("LINA")

    find_bar.replace_current_match()
    cue_texts = [element.text for element in script_tab.script_editor.get_elements() if element.text.isupper()]
    assert cue_texts.count("NELI") == 2  # one of the three cues

    find_bar.type_combo.setCurrentIndex(find_bar.type_combo.findData(ScriptElementType.CHARACTER))
    assert find_bar.replace_all_matches() == 2
    assert "NELI" not in [element.text for element in script_tab.script_editor.get_elements()]
    script_tab.script_editor.undo()  # Replace all is one step
    assert [element.text for element in script_tab.script_editor.get_elements()].count("NELI") == 2


def test_nothing_is_replaced_in_the_original_text(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # Show original: read-only
    script_tab.show()
    find_bar = script_tab.find_bar
    find_bar.show_replace()
    find_bar.search_field.setText("thuna")
    find_bar.replace_field.setText("X")

    assert not find_bar.replace_button.isEnabled()
    assert find_bar.replace_all_matches() == 0
    assert "Thuna" in script_tab.script_text_view.toPlainText()
