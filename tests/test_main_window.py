"""Tests for the main window: language switch, projects with several episodes, global characters."""

from pathlib import Path

import numpy
import pytest
import soundfile
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QAbstractItemView, QApplication, QFileDialog, QInputDialog, QMessageBox, QPushButton

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.text_format import EpisodeFormatting, FormatRun, TextFormat
from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.ai_models import set_automatic_analysis_enabled
from easy_saga.ui.application.settings_dialog import HIGHLIGHT_TAB_INDEX
from easy_saga.ui.common.montage_settings import read_clip_margin_seconds
from easy_saga.ui.common.highlight_colors import load_slot_colors
from easy_saga.ui.episode.script import layout_saving
from easy_saga.ui.main_window import MainWindow
from easy_saga.ui.common.navigation_element_drag import build_element_mime_data, build_list_key, build_section_key
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.ui.episode import episode_page as episode_page_module
from easy_saga.ui.common import speech_model_download
from easy_saga.ui.episode.rushes import rush_transcription
from easy_saga.ui.episode.rushes.rush_transcript_panel import DONE
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    SCENES_ELEMENT_KEY,
    CHARACTERS_PAGE_KEY,
    RUSHES_SECTION_KEY,
    NavigationLayout,
    Placement,
    build_scene_page_key,
    build_episode_element_page_key,
    build_episode_page_key,
    load_navigation_layout,
)

EPISODE_1_TEXT = "\n".join(
    ["NELI -- Par ici !", "JOE -- Oui.", "NELI -- Vite.", "JOE -- Go.", "NELI -- Allez.", "JOE -- Ok."]
)
EPISODE_2_TEXT = "\n".join(
    ["NELI -- Encore moi.", "KERGAN -- Salut.", "NELI -- Bon.", "KERGAN -- Bien.", "NELI -- Ok.", "KERGAN -- Go."]
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _build_window(qtbot) -> MainWindow:
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)
    return window


def _import_two_episodes(qtbot, window: MainWindow, tmp_path: Path) -> None:
    script_paths = [tmp_path / "Episode 1.txt", tmp_path / "Episode 2.txt"]
    script_paths[0].write_text(EPISODE_1_TEXT, encoding="utf-8")
    script_paths[1].write_text(EPISODE_2_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files(script_paths)
    qtbot.waitUntil(lambda: all(not window.episode_pages.get_script_tab(index).is_empty() for index in range(2)))
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 3)


def test_language_switch_updates_labels(app):
    languages = LanguageManager()
    window = MainWindow(languages)
    assert window.menus.go_actors_action.text() == "Actors"

    assert languages.set_language("fr")
    app.processEvents()
    assert window.menus.go_actors_action.text() == "Comédiens"
    assert window.menus.language_menu.title() == "&Langue"

    assert languages.set_language("en")
    app.processEvents()
    assert window.menus.go_actors_action.text() == "Actors"


def test_the_app_starts_in_the_editor_of_an_empty_episode(qtbot):
    window = _build_window(qtbot)

    script_tab = window.episode_pages.get_current_script_tab()
    assert window.episode_pages.count() == 1
    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert not window.project_controller.has_unsaved_changes()


def test_quitting_an_untitled_project_with_changes_asks(qtbot, monkeypatch):
    window = _build_window(qtbot)
    qtbot.keyClicks(window.episode_pages.get_current_script_tab().script_editor, "Episode 1")
    qtbot.waitUntil(window.project_controller.has_unsaved_changes)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Cancel)

    assert not window.close()  # cancelled: the window stays open

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Discard)
    assert window.close()


def test_imported_scripts_become_episodes_with_shared_characters(qtbot, tmp_path: Path):
    window = _build_window(qtbot)

    _import_two_episodes(qtbot, window, tmp_path)

    assert [window.episode_pages.get_episode_title(index) for index in range(2)] == ["Episode 1", "Episode 2"]
    characters_model = window.characters_tab.characters_model
    rows_by_name = {characters_model.get_character(row).name: row for row in range(characters_model.rowCount())}
    neli_appearances = characters_model.get_appearances(rows_by_name["NELI"])
    assert [appearance.episode_title for appearance in neli_appearances] == ["Episode 1", "Episode 2"]


def test_a_saved_project_reopens_without_analyzing_again(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    characters_model = window.characters_tab.characters_model
    neli_row = next(
        row for row in range(characters_model.rowCount()) if characters_model.get_character(row).name == "NELI"
    )
    characters_model.setData(characters_model.index(neli_row, 1), "Jeune sorcière")
    window.episode_pages.get_script_tab(1).show_page_layout("original")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "Ma saga"), ""))
    assert window.save_project_as()
    project_folder = tmp_path / "Ma saga.esaga"
    assert not window.project_controller.has_unsaved_changes()
    window.close()

    reopened_window = _build_window(qtbot)  # the last project is reopened at startup

    assert reopened_window.project_controller.project_folder == project_folder
    episode_pages = reopened_window.episode_pages
    assert [episode_pages.get_episode_title(index) for index in range(episode_pages.count())] == [
        "Episode 1",
        "Episode 2",
    ]
    second_script_tab = episode_pages.get_script_tab(1)
    assert second_script_tab.file_name_label.text() == "Imported from Episode 2.txt"  # no "Loading…": not analyzed
    assert second_script_tab.editor_toolbar.get_page_layout().uses_source_formatting
    reopened_characters = reopened_window.project_controller.get_characters()
    assert {character.name: character.description for character in reopened_characters}["NELI"] == "Jeune sorcière"


def test_open_recent_lists_the_saved_projects_and_opens_one(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    for project_name in ("First saga", "Second saga"):
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, name=project_name: (str(tmp_path / name), ""))
        assert window.save_project_as()
    recent_menu = window.menus.open_recent_menu

    recent_menu.aboutToShow.emit()

    recent_texts = [action.text() for action in recent_menu.actions() if not action.isSeparator()]
    assert recent_texts == ["Second saga", "First saga", "Clear menu"]
    recent_menu.actions()[1].trigger()
    assert window.project_controller.project_folder == tmp_path / "First saga.esaga"


def test_a_saved_project_is_saved_again_automatically(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    window.project_controller._autosave_timer.setInterval(100)  # 3 s in the app: no need to wait that long
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga.esaga"), ""))
    assert window.save_project_as()

    qtbot.keyClicks(window.episode_pages.get_current_script_tab().script_editor, "Scene 1")

    qtbot.waitUntil(window.project_controller.has_unsaved_changes)
    qtbot.waitUntil(lambda: not window.project_controller.has_unsaved_changes(), timeout=5000)
    assert "Scene 1" in next((tmp_path / "saga.esaga" / "episodes").iterdir()).read_text(encoding="utf-8")


def test_the_rushes_of_an_episode_are_saved_with_the_project(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    rush_paths = [tmp_path / "take_2.wav", tmp_path / "take_1.wav"]
    for rush_path in rush_paths:
        soundfile.write(str(rush_path), numpy.zeros(4800, dtype="float32"), 48000)
    rushes_tab = window.episode_pages.get_current_episode_page().rushes_tab

    rushes_tab.add_rush_files(rush_paths)

    assert window.project_controller.has_unsaved_changes()
    window.project_controller.save()
    window.close()
    reopened_window = _build_window(qtbot)
    reopened_rushes_tab = reopened_window.episode_pages.get_current_episode_page().rushes_tab
    assert reopened_rushes_tab.get_rush_paths() == tuple(str(rush_path) for rush_path in rush_paths)


class _OneLineTranscriber:
    def load_model(self):
        pass

    def transcribe(self, rush_path, on_segment, on_progress, is_cancelled):
        segment = SubtitleSegment(0.5, 1.5, "Par ici !")
        on_segment(segment)
        return "fr", (segment,)


def test_a_rush_transcript_is_saved_as_srt_and_comes_back_without_transcribing(qtbot, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(rush_transcription, "get_shared_speech_transcriber", lambda: _OneLineTranscriber())
    set_automatic_analysis_enabled(True)  # the new rush is transcribed on its own
    window = _build_window(qtbot)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    rush_path = tmp_path / "take.wav"
    soundfile.write(str(rush_path), numpy.zeros(48000, dtype="float32"), 48000)
    rushes_tab = window.episode_pages.get_current_episode_page().rushes_tab

    rushes_tab.add_rush_files([rush_path])
    qtbot.waitUntil(lambda: rushes_tab.blocks[0].transcript_panel.state == DONE, timeout=10000)
    window.project_controller.save()
    window.close()

    srt_files = list((tmp_path / "saga.esaga" / "transcripts").glob("*.srt"))
    assert [srt_file.read_text(encoding="utf-8") for srt_file in srt_files] == [
        "1\n00:00:00,500 --> 00:00:01,500\nPar ici !\n"
    ]
    monkeypatch.setattr(rush_transcription, "get_shared_speech_transcriber", lambda: None)  # must not be used
    reopened_tab = _build_window(qtbot).episode_pages.get_current_episode_page().rushes_tab
    assert reopened_tab.get_rush_transcripts()[0].segments == (SubtitleSegment(0.5, 1.5, "Par ici !"),)


def test_tools_speech_to_text_and_a_rush_link_open_the_speech_dialog(qtbot):
    window = _build_window(qtbot)

    window.menus.rush_analysis_action.trigger()
    assert window.rush_analysis_dialog.isVisible()

    window.rush_analysis_dialog.close()
    window.episode_pages.get_current_episode_page().rushes_tab.speech_settings_requested.emit()
    assert window.rush_analysis_dialog.isVisible()


def test_a_hand_made_transcript_line_is_saved_in_the_srt_with_start_and_end(qtbot, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: False)
    window = _build_window(qtbot)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    rush_path = tmp_path / "take.wav"
    soundfile.write(str(rush_path), numpy.zeros(48000 * 3, dtype="float32"), 48000)
    rushes_tab = window.episode_pages.get_current_episode_page().rushes_tab
    rushes_tab.add_rush_files([rush_path])
    qtbot.waitUntil(lambda: rushes_tab.blocks[0].is_loaded(), timeout=10000)
    panel = rushes_tab.blocks[0].transcript_panel

    row = panel.add_line(1.25, 2.5, rush_path)
    panel.change_line_text(row, "Aaaargh !")
    window.project_controller.save()
    window.close()

    (srt_file,) = (tmp_path / "saga.esaga" / "transcripts").glob("*.srt")
    assert srt_file.read_text(encoding="utf-8") == "1\n00:00:01,250 --> 00:00:02,500\nAaaargh !\n"
    reopened_tab = _build_window(qtbot).episode_pages.get_current_episode_page().rushes_tab
    assert reopened_tab.get_rush_transcripts()[0].segments == (SubtitleSegment(1.25, 2.5, "Aaaargh !"),)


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


def test_new_episodes_and_removing_one(qtbot, monkeypatch):
    window = _build_window(qtbot)

    window.menus.new_episode_action.trigger()
    assert [window.episode_pages.get_episode_title(index) for index in range(2)] == ["Episode 1", "Episode 2"]
    qtbot.keyClicks(window.episode_pages.get_current_script_tab().script_editor, "Texte")
    qtbot.waitUntil(lambda: not window.episode_pages.get_current_script_tab().is_empty())
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.menus.close_episode_action.trigger()

    assert window.episode_pages.count() == 1


def test_a_custom_layout_is_offered_in_every_episode(qtbot, monkeypatch):
    window = _build_window(qtbot)
    window.menus.new_episode_action.trigger()
    first_script_tab = window.episode_pages.get_script_tab(0)
    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: True)

    first_script_tab.editor_toolbar.layout_editing_requested.emit(
        first_script_tab.editor_toolbar.get_page_layout(), True
    )

    custom_layouts = window.project_controller.get_page_layouts()
    assert [page_layout.name for page_layout in custom_layouts] == ["My layout 1"]
    second_layout_combo = window.episode_pages.get_script_tab(1).editor_toolbar.layout_combo
    assert second_layout_combo.findData(custom_layouts[0].key) >= 0
    assert window.episode_pages.get_current_script_tab().get_episode().page_layout_key == custom_layouts[0].key
    assert custom_layouts[0].formats[ScriptElementType.CHARACTER].is_all_caps


TYPO_EPISODE_1_TEXT = "\n".join(
    [
        "Coquelicod -- Bonjour.",
        "Joe -- Salut.",
        "Coquelicod -- Ca va ?",
        "Joe -- Oui.",
        "Coquelicod -- Bien.",
        "Joe -- Ok.",
        "Coquelicot -- Hop.",
    ]
)
TYPO_EPISODE_2_TEXT = "\n".join(["Joe -- Encore.", "Coquelicot -- Me revoila.", "Joe -- Super.", "Momo -- Coucou."] * 2)


def _import_typo_episodes(qtbot, window: MainWindow, tmp_path: Path) -> None:
    script_paths = [tmp_path / "Episode 1.txt", tmp_path / "Episode 2.txt"]
    script_paths[0].write_text(TYPO_EPISODE_1_TEXT, encoding="utf-8")
    script_paths[1].write_text(TYPO_EPISODE_2_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files(script_paths)
    qtbot.waitUntil(lambda: all(not window.episode_pages.get_script_tab(index).is_empty() for index in range(2)))
    qtbot.waitUntil(lambda: window.characters_tab.similar_names_panel.pair_count() > 0)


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


SETUP_SCRIPT_TEXT = "\n".join(
    [
        "Jerefa VO -- Bienvenue.",
        "Olrich -- Salut.",
        "Jerefa -- Bonjour.",
        "Olrich -- Ca va ?",
        "Jerefa VO -- Encore moi.",
        "Olrich -- Ok.",
        "Jerefa, essoufflee -- J'arrive.",
        "Olrich -- Bien.",
        "Jerefa, essoufflee -- Ouf.",
    ]
)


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


def test_the_sidebar_shows_episodes_and_follows_the_shown_page(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    second_episode_id = window.episode_pages.get_script_tab(1).get_episode().episode_id
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id

    window.show_page(build_episode_page_key(first_episode_id))
    window.characters_tab.episode_line_requested.emit(second_episode_id, 0)

    assert window.pages_stack.currentWidget() is window.episode_pages
    assert window.episode_pages.get_current_script_tab().get_episode().episode_id == second_episode_id
    assert window.sidebar.currentIndex().data() == "Episode 2"
    window.sidebar.episode_renamed.emit(second_episode_id, "Le retour")
    assert window.episode_pages.get_episode_title(1) == "Le retour"
    window.sidebar.episodes_reordered.emit([second_episode_id, first_episode_id])
    assert [episode.title for episode in window.project_controller.get_project().episodes] == ["Le retour", "Episode 1"]


def test_actors_are_cast_and_saved_with_the_project(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    script_path = tmp_path / "Episode 1.txt"
    script_path.write_text(SETUP_SCRIPT_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 2)
    window.show_page(ACTORS_PAGE_KEY)

    window.actors_page.actor_add_requested.emit()
    actors_page = window.actors_page
    actors_page.name_field.setText("Alice")
    actors_page._send_actor_card()
    jerefa_item = next(
        actors_page.characters_list.item(row)
        for row in range(actors_page.characters_list.count())
        if actors_page.characters_list.item(row).text() == "Jerefa"
    )
    jerefa_item.setCheckState(Qt.CheckState.Checked)

    characters_model = window.characters_tab.characters_model
    jerefa_row = next(
        row for row in range(characters_model.rowCount()) if characters_model.get_character(row).name == "Jerefa"
    )
    assert characters_model.index(jerefa_row, 4).data() == "Alice"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    window.close()
    reopened_window = _build_window(qtbot)
    reopened_jerefa = next(c for c in reopened_window.project_controller.get_characters() if c.name == "Jerefa")
    reopened_actors = reopened_window.project_controller.get_actors()
    assert [actor.name for actor in reopened_actors] == ["Alice"]
    assert reopened_jerefa.actor_id == reopened_actors[0].actor_id


def test_the_project_tree_toggles_from_the_view_menu_and_its_key_outside_text_editing(qtbot):
    window = _build_window(qtbot)
    window.show()
    qtbot.waitExposed(window)
    assert window.sidebar.isVisible()

    window.menus.toggle_project_tree_action.trigger()
    assert not window.sidebar.isVisible()

    with qtbot.waitActive(window):
        window.activateWindow()
    window.show_page(ACTORS_PAGE_KEY)
    actors_button = window.actors_page.add_actor_button
    actors_button.setFocus()
    qtbot.keyClick(actors_button, Qt.Key.Key_T)
    assert window.sidebar.isVisible()
    assert window.menus.toggle_project_tree_action.isChecked()

    window.show_page(build_episode_page_key(window.episode_pages.get_current_script_tab().get_episode().episode_id))
    script_editor = window.episode_pages.get_current_script_tab().script_editor
    script_editor.setFocus()
    qtbot.keyClick(script_editor, Qt.Key.Key_T)
    assert window.sidebar.isVisible()


def test_the_window_title_names_the_project_and_the_shown_page(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id
    second_episode_id = window.episode_pages.get_script_tab(1).get_episode().episode_id

    window.show_page(build_episode_page_key(first_episode_id))
    assert window.windowTitle().endswith(" — Episode 1 — Easy Saga MP3 Creator")
    assert window.windowTitle().startswith("Untitled project")

    window.characters_tab.episode_line_requested.emit(second_episode_id, 0)
    assert window.windowTitle().endswith(" — Episode 2 — Easy Saga MP3 Creator")
    window.sidebar.episode_renamed.emit(second_episode_id, "Le retour")
    assert window.windowTitle().endswith(" — Le retour — Easy Saga MP3 Creator")

    window.show_page(CHARACTERS_PAGE_KEY)
    assert window.windowTitle().endswith(" — Characters — Easy Saga MP3 Creator")


def test_the_c_key_toggles_the_navigator_outside_text_editing(qtbot):
    window = _build_window(qtbot)
    window.show()
    with qtbot.waitActive(window):
        window.activateWindow()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(True)

    script_tab.navigator_button.setFocus()
    qtbot.keyClick(script_tab.navigator_button, Qt.Key.Key_C)
    assert not script_tab.is_navigator_shown()
    assert not window.menus.toggle_navigator_action.isChecked()

    script_tab.script_editor.setFocus()
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_C)
    assert not script_tab.is_navigator_shown()  # typed as a letter

    window.menus.toggle_navigator_action.trigger()
    assert script_tab.is_navigator_shown()


def test_view_show_scenes_toggles_the_scenes_and_shows_a_hidden_navigator(qtbot):
    window = _build_window(qtbot)
    window.show()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(False)

    window.menus.toggle_scenes_action.trigger()
    assert script_tab.is_navigator_shown() and script_tab.navigator.is_scenes_shown()
    assert window.menus.toggle_scenes_action.isChecked()

    window.menus.toggle_scenes_action.trigger()
    assert script_tab.is_navigator_shown() and not script_tab.navigator.is_scenes_shown()
    assert not window.menus.toggle_scenes_action.isChecked()
    assert window.menus.toggle_scenes_action.shortcut().toString() == "S"


def test_tree_nodes_show_the_episode_section_list_and_scene(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id
    layout = (
        NavigationLayout()
        .with_placement(RUSHES_SECTION_KEY, Placement.TREE)
        .with_placement(build_list_key("dialog"), Placement.TREE)
    )

    window.apply_navigation_layout(layout)

    first_page = window.episode_pages.get_episode_page(0)
    assert first_page.section_tab_bar.count() == 2  # Script, Montage
    assert first_page.script_tab.view_selector.view_buttons["dialog"].isHidden()
    window.show_page(build_episode_element_page_key(first_episode_id, RUSHES_SECTION_KEY))
    assert first_page.section_pages.currentWidget() is first_page.rushes_section
    window.show_page(build_episode_element_page_key(first_episode_id, build_list_key("dialog")))
    assert first_page.section_pages.currentWidget() is first_page.script_tab
    assert first_page.script_tab.view_pages.currentWidget() is first_page.script_tab.occurrence_page
    window.show_page(build_scene_page_key(first_episode_id, 2))
    assert first_page.script_tab.view_pages.currentWidget() is first_page.script_tab.script_editor
    assert load_navigation_layout() == layout  # remembered for the next launch


def test_scenes_appear_in_the_tree_when_asked(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Chapitres.txt"
    script_path.write_text(
        "\n".join(["SEQUENCE 01", "NELI -- Ici.", "JOE -- Oui.", "SEQUENCE 02", "NELI -- Vite."]), encoding="utf-8"
    )
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: len(script_tab.list_scenes()) == 2)
    episode_id = script_tab.get_episode().episode_id

    window.apply_navigation_layout(NavigationLayout().with_placement(SCENES_ELEMENT_KEY, Placement.TREE))

    assert window.sidebar.find_item(build_scene_page_key(episode_id, 0)).text() == "SEQUENCE 01"
    assert window.sidebar.find_item(build_scene_page_key(episode_id, 3)).text() == "SEQUENCE 02"


def _find_menu_action(menu, text: str):
    return next((action for action in menu.actions() if action.text() == text), None)


def test_right_click_a_tab_or_list_button_moves_it_to_the_tree(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()

    rushes_menu = episode_page.build_tab_menu(1)
    _find_menu_action(rushes_menu, "Move to tree").trigger()
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TREE)
    assert episode_page.section_tab_bar.count() == 2
    assert _find_menu_action(episode_page.build_tab_menu(0), "Hide") is None  # the script cannot be hidden

    dialog_menu = episode_page.script_tab.view_selector.build_button_menu("dialog")
    _find_menu_action(dialog_menu, "Hide").trigger()
    assert window.navigation_layout.is_in(build_list_key("dialog"), Placement.HIDDEN)
    assert episode_page.script_tab.view_selector.view_buttons["dialog"].isHidden()


def test_customize_tree_dialog_applies_saves_and_resets(qtbot):
    window = _build_window(qtbot)
    dialog = window.navigation.layout_dialog
    window.menus.customize_tree_action.trigger()
    assert dialog.isVisible()

    actors_combo = dialog.placement_combos[ACTORS_PAGE_KEY]
    actors_combo.setCurrentIndex(actors_combo.findData(Placement.HIDDEN.value))
    actors_combo.activated.emit(actors_combo.currentIndex())

    assert window.sidebar.find_item(ACTORS_PAGE_KEY) is None
    assert load_navigation_layout().is_in(ACTORS_PAGE_KEY, Placement.HIDDEN)
    dialog.reset_button.click()
    assert window.navigation_layout == NavigationLayout()
    assert actors_combo.currentData() == Placement.TREE.value
    dialog.close()


def _drop_element(target_widget, element_key: str) -> None:
    """Drop a dragged tree element / tab on a widget, as Qt would after a drag."""
    mime_data = build_element_mime_data(element_key)
    drop_position = QPointF(5, 5)
    target_widget.dragEnterEvent(
        QDragEnterEvent(
            drop_position,
            Qt.DropAction.MoveAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    target_widget.dropEvent(
        QDropEvent(
            drop_position,
            Qt.DropAction.MoveAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )


def test_drag_a_tab_to_the_tree_and_dock_it_back(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    view_selector = episode_page.script_tab.view_selector

    _drop_element(window.sidebar, build_section_key("rushes"))  # the Rushes tab dropped on the tree
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TREE)
    assert episode_page.section_tab_bar.count() == 2
    _drop_element(episode_page, build_section_key("rushes"))  # the Rushes node dropped on the page
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TAB)

    _drop_element(window.sidebar, build_list_key("dialog"))
    assert view_selector.view_buttons["dialog"].isHidden()
    _drop_element(view_selector, build_list_key("dialog"))
    assert not view_selector.view_buttons["dialog"].isHidden()
    _drop_element(view_selector, build_section_key("rushes"))  # a section is not a list: refused
    assert window.navigation_layout == NavigationLayout()


def test_dragging_a_tab_starts_an_element_drag(qtbot, monkeypatch):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    started_drags = []
    monkeypatch.setattr(episode_page_module, "start_element_drag", lambda _widget, key: started_drags.append(key))
    tab_bar = episode_page.section_tab_bar
    press_position = QPointF(tab_bar.tabRect(2).center())
    move_position = press_position + QPointF(0, 40)

    for event_type, position, buttons in (
        (QEvent.Type.MouseButtonPress, press_position, Qt.MouseButton.LeftButton),
        (QEvent.Type.MouseMove, move_position, Qt.MouseButton.LeftButton),
    ):
        mouse_event = QMouseEvent(
            event_type, position, position, Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier
        )
        episode_page.eventFilter(tab_bar, mouse_event)

    assert started_drags == [build_section_key("montage")]


def test_a_character_highlight_color_is_saved_with_the_project(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    script_path = tmp_path / "Episode 1.txt"
    script_path.write_text(SETUP_SCRIPT_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 2)

    window.episode_pages.get_current_script_tab().character_panel.choose_character_color("Olrich", "#123456")

    olrich = next(character for character in window.project_controller.get_characters() if character.name == "Olrich")
    assert olrich.highlight_color == "#123456"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    window.close()
    reopened_window = _build_window(qtbot)
    reopened_panel = reopened_window.episode_pages.get_current_script_tab().character_panel
    qtbot.waitUntil(lambda: reopened_panel.get_own_colors() == {"Olrich": "#123456"})


def test_highlight_colors_of_the_settings_reach_every_episode(qtbot):
    window = _build_window(qtbot)
    script_tab = window.episode_pages.get_current_script_tab()

    script_tab.character_panel.highlight_settings_requested.emit()  # right-click ▸ Highlight colors…
    assert window.settings_dialog.isVisible()
    assert window.settings_dialog.settings_tabs.currentIndex() == HIGHLIGHT_TAB_INDEX
    highlight_page = window.settings_dialog.highlight_colors_page
    highlight_page.add_button.click()

    assert len(load_slot_colors()) == 11
    assert script_tab.character_panel.get_slot_colors() == highlight_page.get_slot_colors()
    highlight_page.remove_slot(0)
    assert script_tab.character_panel.get_slot_colors()[0] == DEFAULT_SLOT_COLORS[1]
    highlight_page.reset_button.click()
    assert load_slot_colors() == list(DEFAULT_SLOT_COLORS)


def test_toggling_the_navigator_from_another_tab_goes_to_the_script_tab(qtbot):
    window = _build_window(qtbot)
    window.show()
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.set_navigator_shown(False)
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].setEnabled(True)
    script_tab.view_selector.view_buttons[ScriptElementType.DIALOG.value].click()

    window.menus.toggle_navigator_action.trigger()

    assert script_tab.view_pages.currentWidget() is script_tab.script_editor
    assert script_tab.navigator.isVisible()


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
    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: True)
    first_tab.editor_toolbar.layout_save_requested.emit(True)  # Save as a new layout…

    custom_layout = window.project_controller.get_page_layouts()[-1]
    assert custom_layout.text_formats == {ScriptElementType.DIALOG: red}
    assert first_tab.get_episode().page_layout_key == custom_layout.key
    assert not first_tab.get_episode().formatting.is_layout_modified
    assert first_tab.script_editor.get_page_layout().text_formats == {ScriptElementType.DIALOG: red}
    second_tab.show_page_layout(custom_layout.key)  # another episode can choose it now
    assert second_tab.script_editor.get_page_layout().text_formats == {ScriptElementType.DIALOG: red}


def test_the_formatting_is_saved_with_the_project(qtbot, tmp_path: Path, monkeypatch):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_tab = window.episode_pages.get_script_tab(0)
    first_tab.script_formatting.change_formatting(
        first_tab.script_formatting.formatting.with_character_format("neli", TextFormat(is_bold=True))
    )
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))

    assert window.save_project_as()
    window.close()
    reopened_tab = _build_window(qtbot).episode_pages.get_script_tab(0)

    assert reopened_tab.get_episode().formatting.character_formats == {"neli": TextFormat(is_bold=True)}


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
    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: True)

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
    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: False)
    script_tab.editor_toolbar.layout_save_requested.emit(False)
    assert window.project_controller.get_page_layouts() == ()
    assert script_tab.get_episode().formatting.character_formats == {"neli": ITALIC}

    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: True)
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


def test_the_settings_have_the_general_shortcuts_and_highlight_tabs(qtbot):
    window = _build_window(qtbot)

    settings_tabs = window.settings_dialog.settings_tabs

    assert [settings_tabs.tabText(index) for index in range(settings_tabs.count())] == [
        "General",
        "Shortcuts",
        "Highlight",
    ]


def test_choosing_another_layout_with_unsaved_changes_offers_to_save_them(qtbot, monkeypatch):
    window = _build_window(qtbot)
    script_tab = _type_formatted_episode(window)
    script_formatting = script_tab.script_formatting
    script_formatting.change_formatting(script_formatting.formatting.with_type_format(ScriptElementType.SCENE, BOLD))
    shown_layout_key = script_tab.editor_toolbar.get_page_layout().key
    _answer_layout_save(monkeypatch, format_row=0, is_taken_by_all=False)
    monkeypatch.setattr(QMessageBox, "exec", lambda question_box: QMessageBox.StandardButton.Save)
    monkeypatch.setattr("easy_saga.ui.main_window.PageLayoutDialog.exec", lambda dialog: True)
    layout_combo = script_tab.editor_toolbar.layout_combo
    other_layout_row = next(
        row for row in range(layout_combo.count()) if layout_combo.itemData(row) not in (shown_layout_key, None)
    )

    layout_combo.setCurrentIndex(other_layout_row)
    layout_combo.activated.emit(other_layout_row)

    saved_layout = window.project_controller.get_page_layouts()[-1]  # Save layout…: the changes are kept
    assert saved_layout.text_formats[ScriptElementType.SCENE] == BOLD
    assert script_tab.get_episode().page_layout_key == saved_layout.key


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


def test_the_pages_never_block_widening_the_project_tree(qtbot):
    window = _build_window(qtbot)

    assert window.pages_stack.minimumSizeHint().width() < 600


def test_a_clip_dialog_double_clicked_in_rushes_shows_its_line_in_the_script(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Chapitres.txt"
    script_path.write_text(
        "\n".join(["SEQUENCE 01", "NELI -- Ici.", "JOE -- Oui.", "SEQUENCE 02", "NELI -- Vite."]), encoding="utf-8"
    )
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: not window.episode_pages.get_script_tab(0).is_empty())
    page = window.episode_pages.get_episode_page(0)
    qtbot.waitUntil(lambda: len(page.script_tab.script_editor.list_element_blocks()) == 5)  # the editor is filled
    page.show_section("rushes")

    page.rushes_tab.script_line_requested.emit(4)  # what a double-click on a clip's dialog asks for

    assert page.section_pages.currentWidget() is page.script_tab
    assert page.script_tab.views.get_current_script_line() == 4


def test_the_clip_margin_of_the_settings_is_remembered_for_the_montage(qtbot):
    window = _build_window(qtbot)
    window.settings_dialog.clip_margin_spin_box.setValue(0.5)
    assert read_clip_margin_seconds() == 0.5
