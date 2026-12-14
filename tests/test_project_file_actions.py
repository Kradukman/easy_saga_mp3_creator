"""Saving and opening projects: save as, reopen without analysing again, recent projects, autosave, and what the
project keeps (rushes, transcripts, actors, colors, formatting)."""

from pathlib import Path

import numpy
import pytest
import soundfile
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.history import list_versions
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.core.project.project_storage import ProjectFileError
from easy_saga.ui.common import model_download
from easy_saga.ui.common.configuration_files import get_personal_configuration_folder
from easy_saga.ui.common.ai_models import set_automatic_analysis_enabled
from easy_saga.ui.common import speech_transcription
from easy_saga.ui.episode.rushes.rush_transcript_panel import DONE
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
)
from main_window_fixtures import SETUP_SCRIPT_TEXT, _build_window, _import_two_episodes


def test_quitting_an_untitled_project_with_changes_asks(qtbot, monkeypatch):
    window = _build_window(qtbot)
    qtbot.keyClicks(window.episode_pages.get_current_script_tab().script_editor, "Episode 1")
    qtbot.waitUntil(window.project_controller.has_unsaved_changes)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Cancel)

    assert not window.close()  # cancelled: the window stays open

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Discard)
    assert window.close()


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

    def transcribe(self, rush_path, on_segment, on_progress, is_cancelled, is_voice_filtered=True):
        segment = SubtitleSegment(0.5, 1.5, "Par ici !")
        on_segment(segment)
        return "fr", (segment,)


def test_a_rush_transcript_is_saved_as_srt_and_comes_back_without_transcribing(qtbot, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(model_download, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(speech_transcription, "get_shared_speech_transcriber", lambda: _OneLineTranscriber())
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
    monkeypatch.setattr(speech_transcription, "get_shared_speech_transcriber", lambda: None)  # must not be used
    reopened_tab = _build_window(qtbot).episode_pages.get_current_episode_page().rushes_tab
    assert reopened_tab.get_rush_transcripts()[0].segments == (SubtitleSegment(0.5, 1.5, "Par ici !"),)


def test_a_hand_made_transcript_line_is_saved_in_the_srt_with_start_and_end(qtbot, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(model_download, "is_speech_model_downloaded", lambda: False)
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
    rushes_linking = window.episode_pages.get_current_episode_page().rushes_tab.dialog_linking
    qtbot.waitUntil(lambda: any(rushes_linking.get_casting().values()), timeout=5000)  # the casting reaches the rushes
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "saga"), ""))
    assert window.save_project_as()
    window.close()
    reopened_window = _build_window(qtbot)
    reopened_jerefa = next(c for c in reopened_window.project_controller.get_characters() if c.name == "Jerefa")
    reopened_actors = reopened_window.project_controller.get_actors()
    assert [actor.name for actor in reopened_actors] == ["Alice"]
    assert reopened_jerefa.actor_id == reopened_actors[0].actor_id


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


def test_an_actor_and_a_contact_kind_are_picked_from_lists_like_in_every_table(qtbot, tmp_path: Path, monkeypatch):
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

    actors_page._add_contact_row()
    contacts_table = actors_page.contacts_table
    contacts_table.clicked.emit(contacts_table.model().index(0, 0))  # a click on the Kind cell: its list
    behavior_menu = next(child for child in contacts_table.children() if hasattr(child, "choice_menu")).choice_menu
    kind_texts = [action.text() for action in behavior_menu.actions() if not action.isSeparator()]
    assert kind_texts[-1] == "Other…"
    next(action for action in behavior_menu.actions() if action.text() == kind_texts[1]).trigger()
    assert actors_page._read_contacts()[0].kind == kind_texts[1]

    characters_tab = window.characters_tab
    characters_tree = characters_tab.characters_tree
    jerefa_index = next(
        characters_tree.model().index(row, 4)
        for row in range(characters_tree.model().rowCount())
        if characters_tree.model().index(row, 0).data() == "Jerefa"
    )
    characters_tree.clicked.emit(jerefa_index)  # a click on the Actor cell: the actors
    actor_menu = characters_tab.table_behavior.choice_menu
    assert [action.text() for action in actor_menu.actions() if not action.isSeparator()] == ["(no actor)", "Alice"]
    next(action for action in actor_menu.actions() if action.text() == "Alice").trigger()
    # Look the row up again: the table is filled again when the casting changes (an old index would be dangling).
    qtbot.waitUntil(
        lambda: any(
            characters_tree.model().index(row, 0).data() == "Jerefa"
            and characters_tree.model().index(row, 4).data() == "Alice"
            for row in range(characters_tree.model().rowCount())
        )
    )


def test_each_project_has_its_configuration_and_the_personal_one_comes_back(qtbot, tmp_path):
    window = _build_window(qtbot)
    controller = window.project_controller
    personal_folder = get_personal_configuration_folder()
    personal_folder.mkdir(parents=True)
    (personal_folder / "rushes.toml").write_text("[matching]\ngood_take_similarity = 0.6\n", encoding="utf-8")
    first, second = tmp_path / "First.esaga", tmp_path / "Second.esaga"
    controller.new_project("First")
    controller.save(first)
    (first / "config").mkdir()
    (first / "config" / "rushes.toml").write_text("[matching]\ngood_take_similarity = 0.9\n", encoding="utf-8")

    controller.open_project(first)
    assert get_configuration().rushes.matching.good_take_similarity == 0.9
    controller.save(second)  # under another name: its configuration and its versions too
    assert (second / "config" / "rushes.toml").read_text(encoding="utf-8") == (
        first / "config" / "rushes.toml"
    ).read_text(encoding="utf-8")
    assert len(list_versions(second / "config", "rushes")) == 1
    (second / "config" / "rushes.toml").write_text("[matching]\ngood_take_similarity = 0.2\n", encoding="utf-8")
    controller.open_project(second)
    assert get_configuration().rushes.matching.good_take_similarity == 0.2
    assert len(list_versions(second / "config", "rushes")) == 2  # edited by hand

    with pytest.raises(ProjectFileError):
        controller.open_project(tmp_path / "gone.esaga")
    assert get_configuration().rushes.matching.good_take_similarity == 0.2  # the project open stays
    controller.new_project("New")
    assert get_configuration().rushes.matching.good_take_similarity == 0.6
