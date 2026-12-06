"""The Script tab of an episode: loading a script (in the background, by drop), its views (editor, read view,
original text, lists), line type corrections, the AI analysis, copy and paste, and its translation."""

from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QMessageBox

from easy_saga.core.episode.script.analysis.ai_type_refinement import DIRECTION_TYPE_EXAMPLES
from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.core.episode.script.character_suggestions import ProjectNameKnowledge
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_structure import SpeechRelation
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.i18n import LanguageManager
from easy_saga.ml.model_result_cache import CachingLabelReranker, CachingTextEmbedder, ModelResultCache
from easy_saga.ui.common.ai_models import SharedAiModels
from easy_saga.ui.episode.script import ai_refinement_controller as ai_refinement_module
from easy_saga.ui.episode.script.editor.element_type_gutter import GUTTER_WIDTH
from easy_saga.ui.episode.script.line_type_presentation import get_type_color, get_type_name
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW
from script_tab_fixtures import (
    _open_characters_script,
    _open_edit_script,
    _open_script_with_scenes,
    _select_characters,
    _show_original,
)


def test_open_script_file_displays_its_text(qtbot, tmp_path: Path):
    script_path = tmp_path / "episode_01.txt"
    script_path.write_text("DUPONT\nBonjour !", encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    script_tab.loading.open_script_file(script_path)

    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText() == "DUPONT\nBonjour !")
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor  # the editor is the default
    assert [element.text for element in script_tab.script_editor.get_elements()] == ["DUPONT", "Bonjour !"]
    assert script_tab.file_name_label.text() == "Imported from episode_01.txt"
    assert script_tab.get_episode().source.file_format == "txt"


def test_a_new_tab_is_an_empty_episode_in_the_editor(qtbot):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.is_empty()
    assert script_tab.file_name_label.text() == "Script typed in the app"
    qtbot.keyClicks(script_tab.script_editor, "Episode 1")
    with qtbot.waitSignal(script_tab.episode_changed):
        pass
    assert not script_tab.is_empty()
    assert script_tab.get_episode().is_text_edited


def test_a_place_line_proposes_the_places_of_the_other_episodes(qtbot):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.show()
    script_tab.set_project_name_knowledge(ProjectNameKnowledge(place_names=("Cave",)))
    script_editor = script_tab.script_editor
    script_editor.set_elements([ScriptElement(ScriptElementType.PLACE, "")])
    script_editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClicks(script_editor, "ca")

    assert script_editor.name_completer.is_shown()


def test_character_cues_are_colored_and_summarized(qtbot, tmp_path: Path):
    script_path = tmp_path / "episode_02.txt"
    script_path.write_text("\n".join(["NELI -- Par ici !", "KERGAN -- Vite !"] * 3), encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    script_tab.loading.open_script_file(script_path)

    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText().startswith("NELI"))
    first_line_formats = script_tab.script_text_view.document().firstBlock().layout().formats()
    character_format = next(format_range for format_range in first_line_formats if format_range.start == 0)
    assert character_format.length == len("NELI")
    assert character_format.format.fontWeight() == QFont.Weight.Bold
    assert script_tab.format_summary_label.text() == "Format: “Name -- dialog” on one line · 2 characters"


def test_unreadable_script_shows_a_warning(qtbot, tmp_path: Path, monkeypatch):
    broken_docx_path = tmp_path / "broken.docx"
    broken_docx_path.write_bytes(b"not a real docx")
    shown_warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown_warnings.append(args))
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    script_tab.loading.open_script_file(broken_docx_path)

    qtbot.waitUntil(lambda: len(shown_warnings) == 1)
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.is_empty()


def test_drag_accepts_supported_script_and_refuses_audio(qtbot, tmp_path: Path):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    def is_drag_accepted(dragged_file_name: str) -> bool:
        mime_data = QMimeData()
        mime_data.setUrls([QUrl.fromLocalFile(str(tmp_path / dragged_file_name))])
        drag_event = QDragEnterEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(script_tab, drag_event)
        return drag_event.isAccepted()

    assert is_drag_accepted("episode_01.fountain")
    assert not is_drag_accepted("take_01.mp3")


def test_dropped_scripts_are_passed_on_to_the_episode_pages(qtbot, tmp_path: Path):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    mime_data = QMimeData()
    script_paths = [tmp_path / "ep1.docx", tmp_path / "ep2.fountain"]
    mime_data.setUrls([QUrl.fromLocalFile(str(script_path)) for script_path in script_paths])
    drop_event = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )

    with qtbot.waitSignal(script_tab.script_files_chosen) as chosen_signal:
        script_tab.loading.drop.eventFilter(script_tab, drop_event)  # Qt only delivers drops of a real drag

    assert chosen_signal.args == [script_paths]


def test_a_script_file_dropped_on_the_editor_is_imported_and_text_drops_stay_in_the_editor(qtbot, tmp_path: Path):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    editor_viewport = script_tab.script_editor.viewport()
    script_path = tmp_path / "ep1.fountain"
    file_data = QMimeData()
    file_data.setUrls([QUrl.fromLocalFile(str(script_path))])
    file_drop = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, file_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )

    with qtbot.waitSignal(script_tab.script_files_chosen) as chosen_signal:
        script_tab.loading.drop.eventFilter(editor_viewport, file_drop)  # Qt only delivers drops of a real drag
    assert chosen_signal.args == [[script_path]]

    text_data = QMimeData()
    text_data.setText("du texte")
    text_drop = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, text_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    assert not script_tab.loading.drop.eventFilter(editor_viewport, text_drop)  # left to the editor


def test_script_tab_is_translated_to_french(qtbot):
    languages = LanguageManager()
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    assert languages.set_language("fr")
    try:
        # The LanguageChange event is delivered through the event loop.
        qtbot.waitUntil(lambda: script_tab.edit_hint_label.text().startswith("Échap : vue lecture · "))
    finally:
        languages.set_language("en")


def test_view_buttons_show_counts_and_switch_views(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    view_buttons = script_tab.view_selector.view_buttons

    assert view_buttons["sound_design"].text() == "Sound design (1)"
    assert not view_buttons["music"].isEnabled()

    view_buttons["sound_design"].click()
    assert script_tab.view_pages.currentWidget() is script_tab.occurrence_page
    assert script_tab.occurrence_table.model().rowCount() == 1

    view_buttons["character"].click()
    assert script_tab.view_pages.currentWidget() is script_tab.character_overview


def test_selecting_a_character_lists_their_lines(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.view_selector.view_buttons["character"].click()

    script_tab.character_overview.select_character(0)  # sorted by lines: Thuna first

    character_lines_model = script_tab.character_overview.character_lines_table.model()
    assert character_lines_model.rowCount() == 61


def test_activating_a_row_jumps_to_the_script_line(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.view_selector.view_buttons["sound_design"].click()

    occurrence_table = script_tab.occurrence_table
    occurrence_table.activated.emit(occurrence_table.model().index(0, 0))

    assert script_tab.view_pages.currentWidget() is script_tab.script_text_view
    assert script_tab.view_selector.view_buttons[SCRIPT_VIEW].isChecked()
    assert script_tab.script_text_view.textCursor().selectedText() == "[Bruitage de porte]"


EMBARQUEMENT_SCRIPT_TEXT = "\n".join(
    [
        "NELI -- Par ici! Il y a une navette prete a partir!",
        "",
        "(Ils se regardent, essoufflés, au bord du quai)",
        "",
        "KERGAN -- Putain mais tout est bouche!",
        "NELI -- Ok! Une nouvelle passerelle!",
        "KERGAN -- Super, Go! Go!",
        "NELI -- Partez en premier!",
        "(Silence)",
    ]
)


def _open_embarquement_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "embarquement.txt"
    script_path.write_text(EMBARQUEMENT_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText().startswith("NELI"))
    _show_original(qtbot, script_tab)  # where the type corrections are made
    return script_tab


def _click_read_view(qtbot, script_tab: ScriptTab, line_index: int = 0) -> None:
    """A plain left click on a line of the original text."""
    text_view = script_tab.script_text_view
    line_cursor = QTextCursor(text_view.document().findBlockByNumber(line_index))
    qtbot.mouseClick(text_view.viewport(), Qt.MouseButton.LeftButton, pos=text_view.cursorRect(line_cursor).center())


def _select_text(script_tab: ScriptTab, selected_text: str) -> None:
    """Select the first occurrence of `selected_text` in the script view."""
    text_view = script_tab.script_text_view
    selection_start = text_view.toPlainText().index(selected_text)
    text_cursor = text_view.textCursor()
    text_cursor.setPosition(selection_start)
    text_cursor.setPosition(selection_start + len(selected_text), QTextCursor.MoveMode.KeepAnchor)
    text_view.setTextCursor(text_cursor)


def _block_format_at(script_tab: ScriptTab, line_index: int, position_in_line: int):
    """Character format the highlighter applied at a position of a line."""
    block_layout = script_tab.script_text_view.document().findBlockByNumber(line_index).layout()
    return next(
        # Copy: the format belongs to a temporary list freed by Qt.
        QTextCharFormat(format_range.format)
        for format_range in block_layout.formats()
        if format_range.start <= position_in_line < format_range.start + format_range.length
    )


def test_change_type_of_selected_text_to_sound_design(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    view_buttons = script_tab.view_selector.view_buttons
    assert view_buttons["sound_design"].text() == "Sound design (0)"
    assert view_buttons["to_check"].text() == "To check (1)"  # the short "(Silence)"

    _select_text(script_tab, "Ils se regardent, essoufflés, au bord du quai")
    target_line_ranges = script_tab.script_text_view.get_target_line_ranges(QPoint(0, 0))
    script_tab.script_text_view.type_change_requested.emit(target_line_ranges, ScriptElementType.SOUND_DESIGN)

    assert target_line_ranges == [(2, 0, len("(Ils se regardent, essoufflés, au bord du quai)"))]  # brackets included
    assert view_buttons["sound_design"].text() == "Sound design (1)"
    sound_design_format = _block_format_at(script_tab, 2, 5)
    assert sound_design_format.foreground().color() == get_type_color(ScriptElementType.SOUND_DESIGN, False)

    _select_text(script_tab, "(Silence)")
    script_tab.script_text_view.type_change_requested.emit(
        script_tab.script_text_view.get_target_line_ranges(QPoint(0, 0)), ScriptElementType.SOUND_DESIGN
    )
    assert view_buttons["sound_design"].text() == "Sound design (2)"
    assert view_buttons["to_check"].text() == "To check (0)"
    assert not view_buttons["to_check"].isEnabled()  # nothing left to check

    script_tab.corrections.undo_stack.undo()
    script_tab.corrections.undo_stack.undo()
    assert view_buttons["sound_design"].text() == "Sound design (0)"
    assert view_buttons["to_check"].text() == "To check (1)"


def test_right_click_without_selection_retypes_the_segment_under_the_mouse(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    text_view = script_tab.script_text_view
    script_tab.resize(800, 600)
    script_tab.show()
    explosions_block = text_view.document().findBlockByNumber(8)
    mouse_position = text_view.cursorRect(QTextCursor(explosions_block)).center() + QPoint(10, 0)

    target_line_ranges = text_view.get_target_line_ranges(mouse_position)

    assert target_line_ranges == [(8, 0, len("(Silence)"))]


def test_jumping_to_a_line_in_the_editor_finds_its_element(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    _click_read_view(qtbot, script_tab)  # back to the editor
    script_tab.view_selector.view_buttons["indication"].click()

    occurrence_table = script_tab.occurrence_table
    occurrence_table.activated.emit(occurrence_table.model().index(0, 0))

    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.script_editor.textCursor().block().text() == "Ils se regardent, essoufflés, au bord du quai"


def test_corrections_are_kept_when_the_episode_is_reloaded(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    _select_text(script_tab, "(Ils se regardent, essoufflés, au bord du quai)")
    script_tab.script_text_view.type_change_requested.emit(
        script_tab.script_text_view.get_target_line_ranges(QPoint(0, 0)), ScriptElementType.MUSIC
    )

    reloaded_script_tab = ScriptTab(script_tab.get_episode())
    qtbot.addWidget(reloaded_script_tab)

    assert reloaded_script_tab.view_selector.view_buttons["music"].text() == "Music (1)"


def test_character_decisions_are_kept_when_the_episode_is_reloaded(qtbot, tmp_path: Path):
    script_tab = _open_characters_script(qtbot, tmp_path)
    script_tab.character_overview.similar_names_panel.merge_requested.emit("Coquelicot", "Coquelicod")

    reloaded_script_tab = ScriptTab(script_tab.get_episode())
    qtbot.addWidget(reloaded_script_tab)

    assert reloaded_script_tab.view_selector.view_buttons["character"].text() == "Characters (5)"


def test_speech_relation_from_the_menu_is_undoable_and_saved(qtbot, tmp_path: Path):
    script_tab = _open_characters_script(qtbot, tmp_path)
    lala_speech = script_tab.state.structure.speeches[1]
    script_lines = script_tab.get_episode().rule_based_script.loaded_script.lines
    new_decisions = script_tab.get_episode().structure_decisions.with_speech_relation(
        lala_speech.first_line_index, script_lines[lala_speech.first_line_index].text, SpeechRelation.INTERJECTION
    )

    script_tab.corrections.change_structure(new_decisions)

    assert script_tab.state.structure.speeches[1].relation == SpeechRelation.INTERJECTION
    assert script_tab.get_episode().structure_decisions == new_decisions
    script_tab.corrections.undo_stack.undo()
    assert script_tab.state.structure.speeches[1].relation == SpeechRelation.REPLY


# ----- AI second opinion (fake models: instant, no download) -----------------

AI_SCRIPT_TEXT = "\n".join(
    ["NELI -- Par ici !", "(Des voix crient au loin)", "KERGAN -- Vite !"]
    + ["NELI -- On y va.", "KERGAN -- Allez !"] * 3
)
_SOUND_EXAMPLE_TEXTS = {
    example.text for example in DIRECTION_TYPE_EXAMPLES if example.element_type == ScriptElementType.SOUND_DESIGN
}


class _FakeSoundEmbedder:
    """Puts "Des voix crient au loin" right next to the sound design examples."""

    model_name = "fake-embedder"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if text in _SOUND_EXAMPLE_TEXTS or "crient" in text else [0.0, 1.0] for text in texts]


class _FakeReranker:
    model_name = "fake-reranker"

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        return [1.0 / len(labels)] * len(labels)


def _use_fake_ai_models(monkeypatch, tmp_path: Path) -> None:
    result_cache = ModelResultCache(tmp_path / "ai_cache.json")
    fake_models = SharedAiModels(
        CachingTextEmbedder(_FakeSoundEmbedder(), result_cache),
        CachingLabelReranker(_FakeReranker(), result_cache),
        result_cache,
    )
    monkeypatch.setattr(ai_refinement_module, "are_ai_models_downloaded", lambda: True)
    monkeypatch.setattr(ai_refinement_module, "get_shared_ai_models", lambda: fake_models)


def _open_ai_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "ai.txt"
    script_path.write_text(AI_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText() == AI_SCRIPT_TEXT)
    return script_tab


def test_without_models_the_tab_offers_to_download_them(qtbot, tmp_path: Path):
    script_tab = _open_ai_script(qtbot, tmp_path)
    assert "download the models" in script_tab.ai_status_label.text()
    with qtbot.waitSignal(script_tab.ai_analysis_requested):
        script_tab.ai_status_label.linkActivated.emit("ai")


def _change_type_of_selected_rows(occurrence_table, element_type):
    from PySide6.QtWidgets import QMenu

    lines_menu = QMenu()
    occurrence_table._add_change_type_menu(lines_menu)
    change_type_menu = lines_menu.actions()[0].menu()
    assert change_type_menu.title() == "Change type"
    next(action for action in change_type_menu.actions() if action.text() == get_type_name(element_type)).trigger()


def test_change_type_in_a_list_tab_retypes_every_selected_row_in_one_undo_step(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    view_buttons = script_tab.view_selector.view_buttons
    view_buttons["sound_design"].click()
    occurrence_table = script_tab.occurrence_table
    occurrence_table.selectRow(0)

    _change_type_of_selected_rows(occurrence_table, ScriptElementType.MUSIC)

    assert view_buttons["sound_design"].text() == "Sound design (0)"
    assert view_buttons["music"].text() == "Music (1)"
    note_count = int(view_buttons["note"].text().rsplit("(", 1)[1].rstrip(")"))
    view_buttons["dialog"].click()
    dialog_count = occurrence_table.model().rowCount()
    occurrence_table.selectRow(0)
    occurrence_table.selectionModel().select(
        occurrence_table.model().index(1, 0),
        occurrence_table.selectionModel().SelectionFlag.Select | occurrence_table.selectionModel().SelectionFlag.Rows,
    )

    _change_type_of_selected_rows(occurrence_table, ScriptElementType.NOTE)

    assert view_buttons["note"].text() == f"Notes ({note_count + 2})"
    assert occurrence_table.model().rowCount() == dialog_count - 2  # they left the Dialog tab
    script_tab.corrections.undo_stack.undo()  # both rows back at once
    assert occurrence_table.model().rowCount() == dialog_count
    assert view_buttons["note"].text() == f"Notes ({note_count})"


def test_ai_retypes_a_direction_in_the_background(qtbot, tmp_path: Path, monkeypatch):
    _use_fake_ai_models(monkeypatch, tmp_path)
    script_tab = _open_ai_script(qtbot, tmp_path)
    sound_design_button = script_tab.view_selector.view_buttons[ScriptElementType.SOUND_DESIGN.value]

    qtbot.waitUntil(lambda: "retyped" in script_tab.ai_status_label.text())

    assert script_tab.ai_status_label.text() == "AI: 1 directions retyped"
    assert sound_design_button.text() == "Sound design (1)"
    script_tab.stop_ai_type_refinement()
    assert sound_design_button.text() == "Sound design (0)"


# ----- Editor: edit mode, live analysis, save -----------------------------------


def test_edit_mode_shows_the_script_as_elements(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    edited_types = [element.element_type for element in script_tab.script_editor.get_elements()[:4]]
    assert edited_types == [
        ScriptElementType.CHARACTER,
        ScriptElementType.DIALOG,
        ScriptElementType.INDICATION,
        ScriptElementType.CHARACTER,
    ]
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor and script_tab.script_editor.isReadOnly()


def test_typing_a_new_character_updates_the_views(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.End)
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Return)  # Dialog -> Character
    qtbot.keyClicks(script_tab.script_editor, "Mere")
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Return)  # Character -> Dialog
    qtbot.keyClicks(script_tab.script_editor, "Attendez !")

    characters_button = script_tab.view_selector.view_buttons["character"]
    qtbot.waitUntil(lambda: characters_button.text() == "Characters (3)")
    assert script_tab.file_name_label.text() == "Imported from hangar.txt (edited)"


def test_original_formatting_layout_is_saved_with_the_episode(qtbot):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)

    script_tab.show_page_layout("original")

    assert script_tab.get_episode().page_layout_key == "original"
    reloaded_script_tab = ScriptTab(script_tab.get_episode())
    qtbot.addWidget(reloaded_script_tab)
    assert reloaded_script_tab.editor_toolbar.get_page_layout().uses_source_formatting


def test_esc_shows_the_formatted_read_view_without_line_types(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.show()
    edited_text = script_tab.script_editor.toPlainText()
    assert script_tab.editor_toolbar.type_combo.isVisible()

    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)
    editor = script_tab.script_editor
    assert script_tab.view_pages.currentWidget() is editor and editor.isReadOnly()
    assert not editor.gutter.isVisible() and not script_tab.editor_toolbar.type_combo.isVisible()
    assert script_tab.editor_toolbar.layout_combo.isVisible()  # the formatting stays
    assert script_tab.edit_hint_label.text() == "Click the script to edit it"
    qtbot.keyClicks(editor, "xyz")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert editor.toPlainText() == edited_text  # nothing typed in the read view


def test_clicking_the_read_view_edits_where_clicked(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.show()
    editor = script_tab.script_editor
    qtbot.keyClick(editor, Qt.Key.Key_Escape)
    third_line = editor.document().findBlockByNumber(2)
    qtbot.mouseClick(
        editor.viewport(), Qt.MouseButton.LeftButton, pos=editor.cursorRect(QTextCursor(third_line)).center()
    )
    assert not editor.isReadOnly() and editor.gutter.isVisible()
    assert editor.textCursor().blockNumber() == 2
    assert script_tab.edit_hint_label.text().startswith("Esc: read view · ")  # and how to pick a cue line


def test_show_original_and_back_to_the_read_view(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    script_tab.show()
    assert script_tab.view_pages.currentWidget() is script_tab.script_text_view
    assert script_tab.show_original_action.isChecked()
    assert not script_tab.editor_toolbar.isVisible()

    qtbot.keyClick(script_tab.script_text_view, Qt.Key.Key_Escape)
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor and script_tab.script_editor.isReadOnly()
    assert script_tab.editor_toolbar.isVisible()

    _show_original(qtbot, script_tab)
    script_tab.show_original_action.trigger()  # unchecked: back to the read view
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor and script_tab.script_editor.isReadOnly()


def test_clicking_the_original_text_edits_at_that_line(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    script_tab.show()
    _click_read_view(qtbot, script_tab, line_index=2)
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert not script_tab.script_editor.isReadOnly()
    assert script_tab.script_editor.textCursor().block().text() == "Ils se regardent, essoufflés, au bord du quai"


def test_selecting_text_in_the_original_text_stays_there(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    script_tab.show()
    _select_text(script_tab, "NELI")
    text_view = script_tab.script_text_view
    release_position = text_view.cursorRect().center()
    qtbot.mouseRelease(text_view.viewport(), Qt.MouseButton.LeftButton, pos=release_position)
    assert script_tab.view_pages.currentWidget() is text_view


def _select_lines(editor, first_line: int, last_line: int) -> None:
    """Select whole lines of the editor, from the start of the first to the end of the last."""
    selection_cursor = QTextCursor(editor.document().findBlockByNumber(first_line))
    last_block = editor.document().findBlockByNumber(last_line)
    selection_cursor.setPosition(last_block.position() + len(last_block.text()), QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(selection_cursor)


def test_the_apply_to_list_follows_the_selection_and_keeps_the_users_choice(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    scope_choice = script_tab.format_scope_choice
    editor = script_tab.script_editor
    dialog_line = next(
        index for index, element in enumerate(editor.get_elements()) if element.element_type == ScriptElementType.DIALOG
    )
    _select_lines(editor, dialog_line, dialog_line)
    assert scope_choice.isEnabled() and scope_choice.count() == 2  # this line, all Dialog lines

    scope_choice.activated.emit(1)  # All Dialog lines
    script_tab.text_format_toolbar.text_format_chosen.emit(TextFormat(is_bold=True))
    assert ScriptElementType.DIALOG in script_tab.layout_controller.script_formatting.formatting.type_formats

    _select_lines(editor, 0, 0)
    assert scope_choice.currentText().startswith("All ")  # the choice is kept on another line type
    editor.moveCursor(QTextCursor.MoveOperation.End)  # no selection: only the letters
    assert not scope_choice.isEnabled()


def test_copy_paste_into_another_script_keeps_the_line_types(qtbot, tmp_path: Path):
    source_tab = _open_edit_script(qtbot, tmp_path)
    source_elements = source_tab.script_editor.get_elements()[:3]
    _select_lines(source_tab.script_editor, 0, 4)  # an empty line separates speeches
    source_tab.script_editor.copy()

    target_tab = ScriptTab()
    qtbot.addWidget(target_tab)
    target_tab.script_editor.paste()

    pasted_elements = target_tab.script_editor.get_elements()
    assert [(element.element_type, element.text) for element in pasted_elements[:3]] == [
        (element.element_type, element.text) for element in source_elements
    ]
    target_tab.script_editor.undo()
    assert target_tab.script_editor.get_elements() == []  # one undo step


def test_pasting_in_the_middle_of_a_line_keeps_its_type_for_the_first_part(qtbot, tmp_path: Path):
    source_tab = _open_edit_script(qtbot, tmp_path)
    editor = source_tab.script_editor
    first_types = [element.element_type for element in editor.get_elements()[:2]]
    _select_lines(editor, 0, 1)  # NELI / Par ici !
    editor.copy()
    scene_cursor = editor.textCursor()
    scene_cursor.movePosition(QTextCursor.MoveOperation.End)
    scene_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
    scene_cursor.movePosition(QTextCursor.MoveOperation.Right)
    editor.setTextCursor(scene_cursor)
    last_type = editor.get_elements()[-1].element_type

    editor.paste()

    pasted_lines = editor.get_elements()[-len(first_types) :]
    assert (pasted_lines[0].text, pasted_lines[0].element_type) == ("ONELI", last_type)  # keeps its type
    assert (pasted_lines[1].text, pasted_lines[1].element_type) == ("Par ici !k.", first_types[1])


def test_copy_from_the_read_view_keeps_the_line_types(qtbot, tmp_path: Path):
    source_tab = _open_edit_script(qtbot, tmp_path)
    qtbot.keyClick(source_tab.script_editor, Qt.Key.Key_Escape)
    assert source_tab.script_editor.isReadOnly()
    source_types = [element.element_type for element in source_tab.script_editor.get_elements()[:2]]
    _select_lines(source_tab.script_editor, 0, 1)  # NELI / Par ici !
    source_tab.script_editor.copy()

    target_tab = ScriptTab()
    qtbot.addWidget(target_tab)
    target_tab.script_editor.paste()

    assert [element.element_type for element in target_tab.script_editor.get_elements()] == source_types


def _list_highlighted_texts(text_widget) -> list[tuple[str, str]]:
    return [
        (selection.cursor.selectedText(), selection.format.background().color().name())
        for selection in text_widget.extraSelections()
    ]


def test_selected_characters_are_highlighted_in_the_original_text_and_the_editor(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    yellow, green = DEFAULT_SLOT_COLORS[:2]

    _select_characters(script_tab, ["Tyfus", "Thuna"])

    original_highlights = _list_highlighted_texts(script_tab.script_text_view)
    assert original_highlights[:3] == [("Tyfus", yellow), ("Thuna", green), ("Tyfus", yellow)]
    assert len(original_highlights) == 63  # Tyfus speaks twice, Thuna 61 times
    script_tab.show_original_action.trigger()  # back to the read view: the editor, read-only
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert _list_highlighted_texts(script_tab.script_editor)[:3] == [
        ("Tyfus", yellow),
        ("Thuna", green),
        ("Tyfus", yellow),
    ]
    script_tab.character_panel.clear_highlight()
    assert script_tab.script_editor.extraSelections() == [] and script_tab.script_text_view.extraSelections() == []


# ----- Characters: rename everywhere, rename or re-assign chosen cue lines ------


# ----- Search: find bar in the script, search fields in the lists ---------------


def test_the_editor_wraps_at_the_page_width_or_narrower_without_side_scroll(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    editor = script_tab.script_editor
    script_tab.resize(1600, 700)
    script_tab.show()
    page_width = round(editor.get_page_layout().text_width * editor.logicalDpiX()) + GUTTER_WIDTH
    assert editor.lineWrapColumnOrWidth() == page_width  # as long as the exported lines

    script_tab.navigator_splitter.setSizes([1200, 400])  # a wide navigator: the text gets narrower
    qtbot.waitUntil(lambda: editor.lineWrapColumnOrWidth() < page_width)

    assert editor.lineWrapColumnOrWidth() <= editor.viewport().width()
    assert editor.horizontalScrollBar().maximum() == 0


def test_the_script_tab_adapts_to_a_narrow_area(qtbot, tmp_path: Path):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.resize(1600, 700)
    script_tab.show()
    wide_heights = (script_tab.view_selector.height(), script_tab.script_tools_row.height())

    script_tab.resize(500, 700)
    qtbot.waitUntil(lambda: script_tab.view_selector.height() > wide_heights[0])

    assert script_tab.minimumSizeHint().width() < 500  # rows wrap instead of blocking the splitters
    assert script_tab.script_tools_row.height() > wide_heights[1]
    assert all(
        script_tab.view_selector.rect().contains(button.geometry())
        for button in script_tab.view_selector.view_buttons.values()
        if not button.isHidden()
    )


def test_each_list_tab_keeps_its_own_search(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    dialog_button = script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value]
    dialog_button.click()

    script_tab.list_search_field.setText("Réplique 5")

    table_model = script_tab.occurrence_table.model()
    assert table_model.rowCount() == 11  # Réplique 5 and 50…59
    script_tab.view_selector.view_buttons[ScriptElementType.SCENE.value].click()
    assert script_tab.list_search_field.text() == "" and table_model.rowCount() == 2
    dialog_button.click()
    assert script_tab.list_search_field.text() == "Réplique 5" and table_model.rowCount() == 11


# ----- Export: whole script, scenes, a character's lines; Fountain or PDF --------
