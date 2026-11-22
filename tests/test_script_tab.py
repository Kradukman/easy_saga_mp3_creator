"""Tests for the Script tab (one episode): background loading, editor by default, corrections and translations."""

from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QKeySequence, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QLabel, QMenu, QMessageBox

from easy_saga.core.episode.script.analysis.ai_type_refinement import DIRECTION_TYPE_EXAMPLES
from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.editing.script_export import CharacterExportMode
from easy_saga.core.episode.script.script_structure import SpeechRelation
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.i18n import LanguageManager
from easy_saga.ml.model_result_cache import CachingLabelReranker, CachingTextEmbedder, ModelResultCache
from easy_saga.ui.episode.script import ai_refinement_controller as ai_refinement_module
from easy_saga.ui.common.ai_models import SharedAiModels
from easy_saga.ui.episode.script.character_rename_menu import add_same_character_menu
from easy_saga.ui.episode.script.editor.element_type_gutter import GUTTER_WIDTH
from easy_saga.ui.episode.script.line_type_presentation import get_type_color
from easy_saga.ui.episode.script.script_export_dialog import ScriptExportDialog
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW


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
        script_tab.loading.eventFilter(script_tab, drop_event)  # Qt only delivers drops of a real drag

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
        script_tab.loading.eventFilter(editor_viewport, file_drop)  # Qt only delivers drops of a real drag
    assert chosen_signal.args == [[script_path]]

    text_data = QMimeData()
    text_data.setText("du texte")
    text_drop = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, text_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    assert not script_tab.loading.eventFilter(editor_viewport, text_drop)  # left to the editor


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


SCRIPT_WITH_SCENES_TEXT = "\n".join(
    ["SEQUENCE 01", "Tyfus - Bien dormi.", "Thuna - Ah oui.", "Tyfus - On y va ?", "[Bruitage de porte]", ""]
    + ["SEQUENCE 02"]
    + [f"Thuna - Réplique {number}." for number in range(60)]
)


def _open_script_with_scenes(qtbot, tmp_path: Path) -> ScriptTab:
    """A Script tab showing a two-scene script, loading finished."""
    script_path = tmp_path / "scenes.txt"
    script_path.write_text(SCRIPT_WITH_SCENES_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.resize(1000, 600)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.scene_panel.scene_list.count() == 2)
    _show_original(qtbot, script_tab)  # lines as in the file
    return script_tab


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


EMBARQUEMENT_SCRIPT_TEXT = "\n".join(
    [
        "NELI -- Par ici! Il y a une navette prete a partir!",
        "",
        "(Explosions en fond, fuites partout)",
        "",
        "KERGAN -- Putain mais tout est bouche!",
        "NELI -- Ok! Une nouvelle passerelle!",
        "KERGAN -- Super, Go! Go!",
        "NELI -- Partez en premier!",
        "(Explosions)",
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


def _show_original(qtbot, script_tab: ScriptTab) -> None:
    """Esc (read view), then right-click ▸ Show original: the text as in the file, colored by type."""
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)
    script_tab.show_original_action.trigger()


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
    assert view_buttons["to_check"].text() == "To check (1)"  # the short "(Explosions)"

    _select_text(script_tab, "Explosions en fond, fuites partout")
    target_line_ranges = script_tab.script_text_view.get_target_line_ranges(QPoint(0, 0))
    script_tab.script_text_view.type_change_requested.emit(target_line_ranges, ScriptElementType.SOUND_DESIGN)

    assert target_line_ranges == [(2, 0, len("(Explosions en fond, fuites partout)"))]  # brackets included
    assert view_buttons["sound_design"].text() == "Sound design (1)"
    sound_design_format = _block_format_at(script_tab, 2, 5)
    assert sound_design_format.foreground().color() == get_type_color(ScriptElementType.SOUND_DESIGN, False)

    _select_text(script_tab, "(Explosions)")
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

    assert target_line_ranges == [(8, 0, len("(Explosions)"))]


def test_jumping_to_a_line_in_the_editor_finds_its_element(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    _click_read_view(qtbot, script_tab)  # back to the editor
    script_tab.view_selector.view_buttons["indication"].click()

    occurrence_table = script_tab.occurrence_table
    occurrence_table.activated.emit(occurrence_table.model().index(0, 0))

    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.script_editor.textCursor().block().text() == "Explosions en fond, fuites partout"


def test_corrections_are_kept_when_the_episode_is_reloaded(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    _select_text(script_tab, "(Explosions en fond, fuites partout)")
    script_tab.script_text_view.type_change_requested.emit(
        script_tab.script_text_view.get_target_line_ranges(QPoint(0, 0)), ScriptElementType.MUSIC
    )

    reloaded_script_tab = ScriptTab(script_tab.get_episode())
    qtbot.addWidget(reloaded_script_tab)

    assert reloaded_script_tab.view_selector.view_buttons["music"].text() == "Music (1)"


CHARACTERS_SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "Joe - Bonjour.",
        "Lala - Salut Joe.",
        "Joe - On y va ?",
        "Lala - Allez.",
        "Joe - Encore ?",
        "Lala - Oui.",
        "Joe + Lala - Oh no, not that !",
        "Coquelicod - Moi aussi.",
        "Coquelicod - Encore.",
        "Coquelicot - Toujours.",
        "Tous - Hourra !",
    ]
)


def _open_characters_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "characters.txt"
    script_path.write_text(CHARACTERS_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText().startswith("SEQUENCE"))
    script_tab.view_selector.view_buttons["character"].click()
    return script_tab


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

EDIT_SCRIPT_TEXT = "\n".join(
    ["NELI -- Par ici !", "(Explosions)", "KERGAN -- Vite !"] + ["NELI -- Go.", "KERGAN -- Ok."] * 2
)


def _open_edit_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "hangar.txt"
    script_path.write_text(EDIT_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText() == EDIT_SCRIPT_TEXT)
    return script_tab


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


def test_export_writes_fountain_and_importing_it_keeps_the_types(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Start)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Down)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Down)  # "(Explosions)" line
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Tab)  # Indication -> Sound design
    edited_elements = script_tab.script_editor.get_elements()
    fountain_path = tmp_path / "hangar.fountain"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "hangar"), ""))

    assert script_tab.export_actions.export_fountain()  # also takes the last typed change into account

    assert fountain_path.is_file() and script_tab.get_episode().export_path == str(fountain_path)
    imported_script_tab = ScriptTab()
    qtbot.addWidget(imported_script_tab)
    imported_script_tab.loading.open_script_file(fountain_path)
    qtbot.waitUntil(lambda: imported_script_tab.script_text_view.toPlainText().startswith("NELI\n"))
    assert imported_script_tab.script_editor.get_elements() == edited_elements
    assert edited_elements[2].element_type == ScriptElementType.SOUND_DESIGN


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
    assert script_tab.script_editor.textCursor().block().text() == "Explosions en fond, fuites partout"


def test_selecting_text_in_the_original_text_stays_there(qtbot, tmp_path: Path):
    script_tab = _open_embarquement_script(qtbot, tmp_path)
    script_tab.show()
    _select_text(script_tab, "NELI")
    text_view = script_tab.script_text_view
    release_position = text_view.cursorRect().center()
    qtbot.mouseRelease(text_view.viewport(), Qt.MouseButton.LeftButton, pos=release_position)
    assert script_tab.view_pages.currentWidget() is text_view


def test_the_scene_panel_has_no_title(qtbot):
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    label_texts = [label.text() for label in script_tab.scene_panel.findChildren(QLabel)]
    assert label_texts == ["No scenes detected"]  # only the empty-list hint: no title above the scenes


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


def _select_characters(script_tab: ScriptTab, character_names: list[str]) -> None:
    """Cmd-click (Ctrl-click) on each name, in this order."""
    character_list = script_tab.character_panel.character_list
    for character_name in character_names:
        character_item = character_list.findItems(character_name, Qt.MatchFlag.MatchExactly)[0]
        character_list.selectionModel().select(
            character_list.indexFromItem(character_item), QItemSelectionModel.SelectionFlag.Select
        )


def _list_highlighted_texts(text_widget) -> list[tuple[str, str]]:
    return [
        (selection.cursor.selectedText(), selection.format.background().color().name())
        for selection in text_widget.extraSelections()
    ]


def test_the_navigator_lists_the_characters_below_the_scenes(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)

    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]
    assert script_tab.navigator.parts_splitter.widget(0) is script_tab.scene_panel
    assert script_tab.navigator.parts_splitter.widget(1) is script_tab.character_panel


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


# ----- Characters: rename everywhere, rename or re-assign chosen cue lines ------


def _list_cue_texts(script_tab: ScriptTab) -> list[str]:
    return [
        element.text
        for element in script_tab.script_editor.get_elements()
        if element.element_type == ScriptElementType.CHARACTER
    ]


def _find_menu_action(menu: QMenu, text: str):
    for action in menu.actions():
        if action.text() == text:
            return action
        if action.menu() is not None and (sub_action := _find_menu_action(action.menu(), text)) is not None:
            return sub_action
    return None


def test_renaming_a_character_rewrites_its_cues_and_keeps_the_speech_relations(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.rename_character("Thuna", "Thunia")  # the script is now edited: one line per element
    first_thuna_line = _list_cue_texts(script_tab).index("Thunia") * 2 + 1  # SEQUENCE 01, then cue/dialog pairs
    edited_lines = script_tab.get_episode().rule_based_script.loaded_script.lines
    assert edited_lines[first_thuna_line].text == "Thunia"
    script_tab.corrections.change_structure(
        script_tab.get_episode().structure_decisions.with_speech_relation(
            first_thuna_line, edited_lines[first_thuna_line].text, SpeechRelation.INTERJECTION
        )
    )

    script_tab.rename_character("Thunia", "Thuna")

    assert _list_cue_texts(script_tab)[:3] == ["Tyfus", "Thuna", "Tyfus"]
    assert script_tab.get_episode().structure_decisions.speech_relations[0][1:] == (
        "Thuna",
        SpeechRelation.INTERJECTION,
    )
    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]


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


def test_renaming_a_character_also_rewrites_the_names_merged_into_it(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.corrections.change_character_decisions(CharacterDecisions().with_merge("Thuna", "Tyfus"))

    script_tab.rename_character("Tyfus", "Tyfius")

    assert set(_list_cue_texts(script_tab)) == {"Tyfius"}


def test_a_merged_name_whose_cues_are_gone_is_a_new_character_when_typed_again(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    script_tab.corrections.change_character_decisions(CharacterDecisions().with_merge("Thuna", "Tyfus"))
    script_tab.rename_character("Tyfus", "Tyfus")  # rewrites the merged Thuna cues: no Thuna written any more
    assert script_tab.get_episode().character_decisions.merged_names == ()

    script_tab.reassign_cue_lines([1], "Thuna")

    character_list = script_tab.character_panel.character_list
    assert [character_list.item(row).text() for row in range(character_list.count())] == ["Thuna", "Tyfus"]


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


def test_a_name_typed_in_a_dialog_row_re_assigns_only_that_line(qtbot, tmp_path: Path):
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
        dialog_table.activated.emit(character_index)  # double-click on the name: edit it
    table_model.setData(character_index, "Lala")

    assert _list_cue_texts(script_tab)[:3] == ["Tyfus", "Thuna", "Lala"]


# ----- Search: find bar in the script, search fields in the lists ---------------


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
    assert find_bar.isVisible() and find_bar.parentWidget() is script_tab.script_area
    assert script_tab.script_area.rect().contains(find_bar.geometry())
    assert find_bar.geometry().right() > script_tab.script_area.width() / 2  # top right
    assert script_tab.script_area.minimumSizeHint().width() < 400  # the navigator can take the room
    find_bar.close_button.click()
    assert not find_bar.isVisible()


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


def test_the_characters_tab_searches_characters_and_lines_apart(qtbot, tmp_path: Path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    overview = script_tab.character_overview
    overview.select_character_named("Thuna")

    overview.lines_search_field.setText("réplique 1")
    overview.character_search_field.setText("thu")

    assert overview.characters_tree.model().rowCount() == 1
    assert overview.character_lines_table.model().rowCount() == 11  # Réplique 1 and 10…19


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


# ----- Export: whole script, scenes, a character's lines; Fountain or PDF --------


def _export_with(monkeypatch, export_path: Path, configure_dialog) -> list:
    """The export dialog is set by `configure_dialog` and accepted; the file goes to `export_path`."""
    seen_choices = []

    def fake_exec(dialog: ScriptExportDialog) -> bool:
        configure_dialog(dialog)
        seen_choices.append(dialog.get_choice())
        return True

    monkeypatch.setattr(ScriptExportDialog, "exec", fake_exec)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(export_path), ""))
    return seen_choices


def _choose_format(dialog: ScriptExportDialog, file_format: str) -> None:
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData(file_format))


def test_the_export_opens_on_the_format_of_the_imported_file(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # imported from a .txt file
    export_path = tmp_path / "episode.txt"
    seen_choices = _export_with(monkeypatch, export_path, lambda dialog: None)

    assert script_tab.export_actions.open_export_dialog()

    assert seen_choices[0].file_format == "txt"
    assert "SEQUENCE 01" in export_path.read_text(encoding="utf-8")


def test_chosen_scenes_are_exported_as_fountain(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "scene 2.fountain"

    def choose_scene_2_as_fountain(dialog: ScriptExportDialog) -> None:
        dialog.preselect_scenes([1])
        _choose_format(dialog, "fountain")

    _export_with(monkeypatch, export_path, choose_scene_2_as_fountain)

    assert script_tab.export_actions.open_export_dialog()

    exported_text = export_path.read_text(encoding="utf-8")
    assert "SEQUENCE 02" in exported_text and "SEQUENCE 01" not in exported_text


def test_a_character_s_dialog_only_is_exported(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "tyfus.fountain"

    def choose_tyfus_dialog_only(dialog: ScriptExportDialog) -> None:
        dialog.preselect_character("Tyfus")
        dialog.mode_radios[CharacterExportMode.DIALOG_ONLY].setChecked(True)
        _choose_format(dialog, "fountain")

    _export_with(monkeypatch, export_path, choose_tyfus_dialog_only)
    assert script_tab.export_actions.open_export_dialog()

    exported_lines = [line for line in export_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert exported_lines == ["!Bien dormi.", "!On y va ?"]  # plain paragraphs: forced action in Fountain


def test_the_whole_script_is_exported_as_pdf(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "episode.pdf"
    _export_with(monkeypatch, export_path, lambda dialog: _choose_format(dialog, "pdf"))

    assert script_tab.export_actions.open_export_dialog()

    assert export_path.read_bytes().startswith(b"%PDF")


def test_export_these_scenes_goes_straight_to_the_file_and_the_character_export_asks(qtbot, tmp_path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    seen_choices = _export_with(monkeypatch, tmp_path / "export.fountain", lambda dialog: None)
    scene_list = script_tab.scene_panel.scene_list
    scene_list.item(0).setSelected(True)
    scene_list.item(1).setSelected(True)

    script_tab.scene_panel.export_action.trigger()  # navigator: Export these scenes…: no export popup
    assert seen_choices == []
    exported_text = (tmp_path / "export.fountain").read_text(encoding="utf-8")  # the extension gives the format
    assert "SEQUENCE 01" in exported_text and "SEQUENCE 02" in exported_text

    script_tab.character_overview.character_export_requested.emit("Thuna")  # how to export: still asked
    assert [(choice.kind, choice.character_name) for choice in seen_choices] == [("character", "Thuna")]


def test_export_these_scenes_takes_the_format_of_the_chosen_file_type(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    offered_filters = []

    def choose_pdf_type(_parent, _title, _proposed_path, file_filters):
        offered_filters.append(file_filters)
        return str(tmp_path / "scenes"), "PDF files (*.pdf)"  # no extension typed

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_pdf_type)
    assert script_tab.export_actions.export_scenes([0])

    assert offered_filters[0].split(";;")[:2] == [
        "Text files (*.txt)",
        "PDF files (*.pdf)",
    ]  # the imported format first
    assert (tmp_path / "scenes.pdf").read_bytes().startswith(b"%PDF")
