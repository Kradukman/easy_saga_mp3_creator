"""Tests for the layout popup: its sample script is formatted directly (WYSIWYG)."""

from dataclasses import replace

from PySide6.QtGui import QTextCursor

from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.page_layout_dialog import PageLayoutDialog


def _put_cursor_on_sample_line(dialog: PageLayoutDialog, element_index: int) -> None:
    sample_block = dialog.preview_editor._list_element_blocks()[element_index]
    dialog.preview_editor.setTextCursor(QTextCursor(sample_block))


def test_a_format_chosen_on_a_sample_line_goes_to_its_line_type(qtbot):
    dialog = PageLayoutDialog(US_PODCAST_LAYOUT, can_delete=False)
    qtbot.addWidget(dialog)
    _put_cursor_on_sample_line(dialog, 0)  # the scene line

    assert dialog.format_toolbar.bold_button.isChecked()  # the toolbar shows the line: scenes are bold here
    dialog.format_toolbar.italic_button.click()
    dialog.format_toolbar.text_format_chosen.emit(TextFormat(text_color="#ff0000"))

    assert dialog.get_page_layout().text_formats == {Type.SCENE: TextFormat(is_italic=True, text_color="#ff0000")}
    assert dialog.preview_editor.get_shown_format_at_cursor().text_color == "#ff0000"  # drawn at once
    dialog.format_toolbar.clear_button.click()
    assert dialog.get_page_layout().text_formats == {}


def test_the_sample_shows_a_layout_s_text_formats(qtbot):
    layout = replace(US_PODCAST_LAYOUT, text_formats={Type.NOTE: TextFormat(text_color="#00ff00")})
    dialog = PageLayoutDialog(layout, can_delete=False)
    qtbot.addWidget(dialog)

    _put_cursor_on_sample_line(dialog, 9)  # the note

    assert dialog.preview_editor.get_shown_format_at_cursor().text_color == "#00ff00"
    assert dialog.get_page_layout().text_formats == {Type.NOTE: TextFormat(text_color="#00ff00")}


def test_a_new_layout_has_no_delete_button(qtbot):
    dialog = PageLayoutDialog(US_PODCAST_LAYOUT, can_delete=False)
    qtbot.addWidget(dialog)
    dialog.show()

    assert not dialog.delete_button.isVisible()
