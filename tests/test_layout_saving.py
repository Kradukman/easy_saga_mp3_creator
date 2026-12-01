"""Page layouts changed in an episode: kept there, saved as a custom layout for every episode, or cancelled."""

from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import EpisodeFormatting, FormatRun, TextFormat
from easy_saga.ui.episode.script import layout_saving
from easy_saga.ui.main_window import MainWindow
from main_window_fixtures import (
    _build_window,
    _import_two_episodes,
)


def test_a_custom_layout_is_offered_in_every_episode(qtbot, monkeypatch):
    window = _build_window(qtbot)
    window.menus.new_episode_action.trigger()
    first_script_tab = window.episode_pages.get_script_tab(0)
    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: True)

    first_script_tab.editor_toolbar.layout_editing_requested.emit(
        first_script_tab.editor_toolbar.get_page_layout(), True
    )

    custom_layouts = window.project_controller.get_page_layouts()
    assert [page_layout.name for page_layout in custom_layouts] == ["My layout 1"]
    second_layout_combo = window.episode_pages.get_script_tab(1).editor_toolbar.layout_combo
    assert second_layout_combo.findData(custom_layouts[0].key) >= 0
    assert window.episode_pages.get_current_script_tab().get_episode().page_layout_key == custom_layouts[0].key
    assert custom_layouts[0].formats[ScriptElementType.CHARACTER].is_all_caps


def test_a_layout_changed_in_one_episode_stays_there_until_saved_as_a_custom_layout(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_tab, second_tab = window.episode_pages.get_script_tab(0), window.episode_pages.get_script_tab(1)
    window.episode_pages.show_episode(first_tab.get_episode().episode_id)  # the episode the user works in
    red = TextFormat(text_color="#ff0000")

    first_tab.script_formatting.change_formatting(
        first_tab.script_formatting.formatting.with_type_format(ScriptElementType.DIALOG, red)
    )

    assert first_tab.editor_toolbar.layout_combo.currentText().endswith("(modified)")
    assert first_tab.script_editor.get_page_layout().text_formats == {ScriptElementType.DIALOG: red}
    assert second_tab.script_editor.get_page_layout().text_formats == {}  # other episodes keep the layout
    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: True)
    first_tab.editor_toolbar.layout_save_requested.emit(True)  # Save as a new layout…

    custom_layout = window.project_controller.get_page_layouts()[-1]
    assert custom_layout.text_formats == {ScriptElementType.DIALOG: red}
    assert first_tab.get_episode().page_layout_key == custom_layout.key
    assert not first_tab.get_episode().formatting.is_layout_modified
    assert first_tab.script_editor.get_page_layout().text_formats == {ScriptElementType.DIALOG: red}
    second_tab.show_page_layout(custom_layout.key)  # another episode can choose it now
    assert second_tab.script_editor.get_page_layout().text_formats == {ScriptElementType.DIALOG: red}


def _type_formatted_episode(window: MainWindow):
    """The current episode typed with three indications formatted on their own (red, bold, red) and NELI in italic."""
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.script_editor.set_elements(
        [
            ScriptElement(ScriptElementType.SCENE, "SEQUENCE 01"),
            ScriptElement(ScriptElementType.INDICATION, "Il entre", format_runs=(FormatRun(0, 8, RED),)),
            ScriptElement(ScriptElementType.CHARACTER, "NELI"),
            ScriptElement(ScriptElementType.DIALOG, "Salut."),
            ScriptElement(ScriptElementType.INDICATION, "Il sort", format_runs=(FormatRun(0, 7, BOLD),)),
            ScriptElement(ScriptElementType.INDICATION, "Il revient", format_runs=(FormatRun(0, 10, RED),)),
        ]
    )
    script_tab._on_editor_elements_changed()
    script_formatting = script_tab.script_formatting
    script_formatting.change_formatting(script_formatting.formatting.with_character_format("neli", ITALIC))
    return script_tab


RED, BOLD, ITALIC = TextFormat(text_color="#ff0000"), TextFormat(is_bold=True), TextFormat(is_italic=True)


def _answer_layout_save(monkeypatch, format_row: int, is_taken_by_all: bool) -> None:
    """The Save layout popup gets this answer for every line type formatted in several ways."""

    def answer(choices_dialog: layout_saving.LayoutSaveChoicesDialog) -> bool:
        assert len(choices_dialog.format_combos) == 1  # one popup, one row: the Indication lines
        for element_type, format_combo in choices_dialog.format_combos.items():
            format_combo.setCurrentIndex(format_row)
            choices_dialog.take_layout_format_boxes[element_type].setChecked(is_taken_by_all)
        return True

    monkeypatch.setattr(layout_saving.LayoutSaveChoicesDialog, "exec", answer)


def test_saving_a_layout_keeps_the_chosen_formats_and_cleans_the_episode(qtbot, monkeypatch):
    window = _build_window(qtbot)
    script_tab = _type_formatted_episode(window)
    _answer_layout_save(monkeypatch, format_row=1, is_taken_by_all=True)  # bold, for every Indication line
    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: True)

    script_tab.editor_toolbar.layout_save_requested.emit(True)  # Save as a new layout…

    custom_layout = window.project_controller.get_page_layouts()[-1]
    assert custom_layout.text_formats == {ScriptElementType.INDICATION: BOLD}
    assert custom_layout.character_formats == {"neli": ITALIC}
    assert script_tab.get_episode().page_layout_key == custom_layout.key
    assert script_tab.get_episode().formatting == EpisodeFormatting()
    assert all(not element.format_runs for element in script_tab.script_editor.get_elements())


def test_a_cancelled_layout_save_changes_nothing_and_save_layout_updates_a_custom_one(qtbot, monkeypatch):
    window = _build_window(qtbot)
    script_tab = _type_formatted_episode(window)
    _answer_layout_save(monkeypatch, format_row=0, is_taken_by_all=False)  # red; bold stays on its line
    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: False)
    script_tab.editor_toolbar.layout_save_requested.emit(False)
    assert window.project_controller.get_page_layouts() == ()
    assert script_tab.get_episode().formatting.character_formats == {"neli": ITALIC}

    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: True)
    script_tab.editor_toolbar.layout_save_requested.emit(False)  # a built-in layout: saved as a new one
    custom_layout = window.project_controller.get_page_layouts()[-1]
    assert custom_layout.text_formats == {ScriptElementType.INDICATION: RED}
    assert [element.format_runs for element in script_tab.script_editor.get_elements()][4] == (FormatRun(0, 7, BOLD),)

    script_formatting = script_tab.script_formatting
    script_formatting.change_formatting(script_formatting.formatting.with_type_format(ScriptElementType.SCENE, BOLD))
    script_tab.editor_toolbar.layout_save_requested.emit(False)  # Save layout: the same custom layout
    assert len(window.project_controller.get_page_layouts()) == 1
    assert window.project_controller.get_page_layouts()[0].text_formats == {
        ScriptElementType.INDICATION: RED,
        ScriptElementType.SCENE: BOLD,
    }


def test_choosing_another_layout_with_unsaved_changes_offers_to_save_them(qtbot, monkeypatch):
    window = _build_window(qtbot)
    script_tab = _type_formatted_episode(window)
    script_formatting = script_tab.script_formatting
    script_formatting.change_formatting(script_formatting.formatting.with_type_format(ScriptElementType.SCENE, BOLD))
    shown_layout_key = script_tab.editor_toolbar.get_page_layout().key
    _answer_layout_save(monkeypatch, format_row=0, is_taken_by_all=False)
    monkeypatch.setattr(QMessageBox, "exec", lambda question_box: QMessageBox.StandardButton.Save)
    monkeypatch.setattr("easy_saga.ui.page_layout_editing.PageLayoutDialog.exec", lambda dialog: True)
    layout_combo = script_tab.editor_toolbar.layout_combo
    other_layout_row = next(
        row for row in range(layout_combo.count()) if layout_combo.itemData(row) not in (shown_layout_key, None)
    )

    layout_combo.setCurrentIndex(other_layout_row)
    layout_combo.activated.emit(other_layout_row)

    saved_layout = window.project_controller.get_page_layouts()[-1]  # Save layout…: the changes are kept
    assert saved_layout.text_formats[ScriptElementType.SCENE] == BOLD
    assert script_tab.get_episode().page_layout_key == saved_layout.key
