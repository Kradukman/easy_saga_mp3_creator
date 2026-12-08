"""An episode's page: its sections (Script, Rushes, Montage), their tabs, and the links between them."""

from dataclasses import replace
from pathlib import Path

import numpy
import soundfile

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.project.project_model import Episode
from easy_saga.ui.common import navigation_element_drag
from easy_saga.ui.common.navigation_element_drag import build_section_key
from easy_saga.ui.episode.episode_page import MONTAGE_SECTION, EpisodePage
from main_window_fixtures import (
    _build_window,
)


def test_dragging_a_tab_starts_an_element_drag(qtbot, monkeypatch):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    started_drags = []
    monkeypatch.setattr(navigation_element_drag, "start_element_drag", lambda _widget, key: started_drags.append(key))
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
        episode_page.tab_drag.eventFilter(tab_bar, mouse_event)

    assert started_drags == [build_section_key("sound_design")]  # the third tab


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


def test_the_episode_page_shows_the_montage_tab_with_its_script_and_rushes(qtbot):
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    episode = Episode("e1", "Episode 1", analyzed_script, analyzed_script, is_text_edited=True)
    episode_page = EpisodePage(episode)
    qtbot.addWidget(episode_page)
    episode_page.show_section(MONTAGE_SECTION)
    assert episode_page.section_pages.currentWidget() is episode_page.montage_section
    montage_section = episode_page.montage_section
    assert montage_section.tab_pages.currentWidget() is montage_section.characters_tab  # Characters, first
    assert not episode_page.montage_tab.generate_button.isEnabled()  # no rush yet


def _build_episode_with_rushes(tmp_path: Path, rush_count: int) -> Episode:
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    rush_paths = []
    for index in range(rush_count):
        rush_path = tmp_path / f"take{index}.wav"
        soundfile.write(str(rush_path), numpy.zeros(16000, dtype="float32"), 16000)
        rush_paths.append(str(rush_path))
    rush_paths.append(str(tmp_path / "gone.wav"))  # a saved rush whose file is gone: shown missing, not waited for
    return Episode(
        "e1", "Episode 1", analyzed_script, analyzed_script, is_text_edited=True, rush_paths=tuple(rush_paths)
    )


def test_an_opened_episode_prepares_its_rushes_without_showing_their_tab(qtbot, tmp_path: Path):
    episode_page = EpisodePage(_build_episode_with_rushes(tmp_path, 2))
    qtbot.addWidget(episode_page)
    episode_page.show()
    assert episode_page.rushes_tab.blocks == []  # nothing before the episode is opened
    refreshes = []
    episode_page.montage_tab.refresh = lambda: refreshes.append("montage")
    episode_page.rushes_section.characters_tab.refresh = lambda: refreshes.append("characters")

    episode_page.preparation.start()
    assert episode_page.preparation.bar.isVisible()
    assert episode_page.preparation.status_label.text() == "Preparing the episode: reading the rushes 0 / 3…"
    qtbot.waitUntil(episode_page.preparation.is_done, timeout=10000)

    assert len(episode_page.rushes_tab.blocks) == 3  # built while the Script tab stayed shown
    assert episode_page.section_pages.currentWidget() is episode_page.script_tab
    assert all(block.is_loaded() for block in episode_page.rushes_tab.blocks[:2])
    assert not episode_page.preparation.bar.isVisible()
    assert refreshes == ["characters", "montage"]
    episode_page.preparation.start()  # once only
    assert refreshes == ["characters", "montage"]


def test_an_episode_without_rushes_shows_no_preparation_bar(qtbot, tmp_path: Path):
    episode = replace(_build_episode_with_rushes(tmp_path, 0), rush_paths=())
    episode_page = EpisodePage(episode)
    qtbot.addWidget(episode_page)
    episode_page.show()
    episode_page.preparation.start()
    assert not episode_page.preparation.bar.isVisible()
    qtbot.waitUntil(episode_page.preparation.is_done)


def test_the_current_episode_of_a_window_is_prepared(qtbot):
    window = _build_window(qtbot)
    assert window.episode_pages.get_current_episode_page().preparation._is_started


def test_the_sound_design_tab_is_between_rushes_and_montage(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    tab_bar = episode_page.section_tab_bar
    assert [tab_bar.tabText(index) for index in range(tab_bar.count())] == [
        "Script",
        "Rushes",
        "Sound design",
        "Edit and Mix",
        "Finish",
    ]
    window.menus.go_sound_design_action.trigger()
    assert episode_page.section_pages.currentWidget() is episode_page.sound_design_tab
    assert window.menus.go_sound_design_action.shortcut().toString() == "Ctrl+5"


def test_finish_is_the_last_tab_reached_by_its_go_action(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()

    window.menus.go_finish_action.trigger()

    assert episode_page.section_pages.currentWidget() is episode_page.finish_section
    assert window.menus.go_finish_action.shortcut().toString() == "Ctrl+7"
    assert window.menus.go_montage_action.shortcut().toString() == "Ctrl+6"


def _episode_page_with_a_reaper_project(qtbot, tmp_path, followed=""):
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    episode = Episode(
        "e1", "Episode 1", analyzed_script, analyzed_script, is_text_edited=True, followed_reaper_project=followed
    )
    episode_page = EpisodePage(episode)
    qtbot.addWidget(episode_page)
    return episode_page


def _write_reaper_project(path: Path) -> Path:
    path.write_text('<REAPER_PROJECT 0.1 "7.0" 0\n  <TRACK\n    NAME "Joe"\n  >\n>\n', encoding="utf-8")
    return path


def test_the_reaper_project_chosen_in_ongoing_is_scripts_and_mappings_and_saved(qtbot, tmp_path):
    episode_page = _episode_page_with_a_reaper_project(qtbot, tmp_path)
    project_path = _write_reaper_project(tmp_path / "Episode 1.rpp")
    montage_section = episode_page.montage_section

    with qtbot.waitSignal(episode_page.script_tab.playhead_follow.followed_project_changed):
        montage_section.ongoing_tab.open_reaper_project(project_path)

    assert episode_page.script_tab.playhead_follow.followed_path == str(project_path)
    assert montage_section.mapping_tab.picker.project_path == project_path
    assert episode_page.get_episode().followed_reaper_project == str(project_path)


def test_the_reaper_project_chosen_in_script_is_opened_in_ongoing_and_mapping(qtbot, tmp_path):
    episode_page = _episode_page_with_a_reaper_project(qtbot, tmp_path)
    project_path = _write_reaper_project(tmp_path / "Episode 1.rpp")

    episode_page.script_tab.playhead_follow.follow_project(str(project_path))

    assert episode_page.montage_section.ongoing_tab.picker.project_path == project_path
    assert episode_page.montage_section.mapping_tab.picker.project_path == project_path


def test_the_saved_reaper_project_is_opened_everywhere_at_the_next_opening(qtbot, tmp_path):
    project_path = _write_reaper_project(tmp_path / "Episode 1.rpp")

    episode_page = _episode_page_with_a_reaper_project(qtbot, tmp_path, followed=str(project_path))

    assert episode_page.montage_section.ongoing_tab.file_label.text() == str(project_path)
    assert episode_page.montage_section.mapping_tab.picker.project_path == project_path
