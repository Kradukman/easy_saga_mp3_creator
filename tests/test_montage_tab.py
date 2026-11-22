"""The Montage tab: waits for linked clips, writes the Reaper project chosen in the save dialog, says what it wrote."""

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.ui.common.montage_settings import save_clip_margin_seconds
from easy_saga.ui.episode.episode_page import MONTAGE_SECTION, EpisodePage
from easy_saga.ui.episode.montage.montage_tab import LAST_MONTAGE_FOLDER_SETTING, MontageInputs, MontageTab
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.project.project_model import Episode

DIALOG = DialogLine(2, "JOE", "SCENE 1", "Hello all.")


def _inputs(rush_folder, is_linked=True):
    link = ClipLink(DIALOG.line_index, DIALOG.text) if is_linked else None
    transcript = RushTranscript(
        str(rush_folder / "day1.wav"),
        "en",
        1,
        1,
        (SubtitleSegment(1.0, 2.0, "Hello all."), SubtitleSegment(3.0, 4.0, "Hello all!")),
        (ClipMarks(link, TakeKind.GOOD), ClipMarks(link, TakeKind.BAD)),
    )
    return MontageInputs("Episode 1", (DIALOG,), (transcript,), {})


def test_the_button_waits_for_a_clip_linked_to_a_dialog(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path, is_linked=False))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    assert not montage_tab.generate_button.isEnabled()
    assert "Rushes tab" in montage_tab.status_label.text()


def test_the_project_is_written_where_the_user_chose_and_the_tab_says_what_it_holds(qtbot, tmp_path, monkeypatch):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    chosen_path = tmp_path / "montage"
    asked_paths = []

    def choose_path(_parent, _caption, default_path, _filter):
        asked_paths.append(default_path)
        return str(chosen_path), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_path)

    montage_tab.generate_button.click()

    written_text = (tmp_path / "montage.rpp").read_text(encoding="utf-8")
    assert 'NAME "JOE"' in written_text and 'NAME "Bad take 1"' in written_text
    assert asked_paths == [str(tmp_path / "Episode 1.rpp")]  # next to the first rush
    assert "1 characters, 2 clips on 2 tracks" in montage_tab.status_label.text()


def test_an_unchecked_kind_is_left_out_of_the_montage(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.bad_check_box.setChecked(False)
    assert "1 characters, 1 clips on 1 tracks" in montage_tab.status_label.text()
    reopened_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(reopened_tab)
    assert not reopened_tab.bad_check_box.isChecked()  # remembered


def test_each_kind_box_leaves_its_takes_out_and_no_box_leaves_nothing_to_generate(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))  # one good take and one bad take
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()

    montage_tab.good_check_box.setChecked(False)
    assert "1 characters, 1 clips on 1 tracks" in montage_tab.status_label.text()  # the bad take left
    montage_tab.bad_check_box.setChecked(False)
    assert not montage_tab.generate_button.isEnabled()  # nothing to write
    montage_tab.improvisation_check_box.setChecked(False)  # no improvisation here: still nothing
    assert not montage_tab.generate_button.isEnabled()


def test_the_project_is_proposed_in_the_last_montage_folder(qtbot, tmp_path, monkeypatch):
    last_folder = tmp_path / "montages"
    last_folder.mkdir()
    QSettings().setValue(LAST_MONTAGE_FOLDER_SETTING, str(last_folder))
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    asked_paths = []

    def cancel_after_noting_the_path(_parent, _caption, proposed_path, _filter):
        asked_paths.append(proposed_path)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", cancel_after_noting_the_path)

    montage_tab.generate_button.click()

    assert asked_paths == [str(last_folder / "Episode 1.rpp")]


def test_the_clip_margin_of_the_settings_widens_the_clips(qtbot, tmp_path):
    save_clip_margin_seconds(0.5)
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    first_clip = montage_tab.generate_reaper_project(tmp_path / "montage.rpp").list_tracks()[0].clips[0]
    assert (first_clip.rush_start_seconds, first_clip.length_seconds) == (0.5, 2.0)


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
    assert episode_page.section_pages.currentWidget() is episode_page.montage_tab
    assert not episode_page.montage_tab.generate_button.isEnabled()  # no rush yet
