"""The Montage tab: waits for linked clips, writes the Reaper project chosen in the save dialog, says what it wrote."""

import re
from dataclasses import replace
from pathlib import Path

import numpy
import soundfile
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.episode.montage.montage_model import MontagePlace, PlacesLayout, TakesLayout
from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.montage.reaper_backups import list_project_backups
from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.montage_settings import (
    read_is_plugins_on_folders,
    read_takes_layout,
    read_is_sound_design_added,
    read_montage_colors,
    read_places_layout,
    save_clip_fade_seconds,
    save_clip_margin_seconds,
    save_is_sound_design_added,
    save_montage_color,
)
from easy_saga.ui.common.reaper.reaper_settings import REAPER_RESOURCE_FOLDER_SETTING
from easy_saga.ui.episode.montage.montage_tab import LAST_MONTAGE_FOLDER_SETTING, MontageInputs, MontageTab
from reaper_plugins_fixtures import write_reaeq_presets

DIALOG = DialogLine(2, "JOE", "SCENE 1", "Hello all.")


def _inputs(rush_folder, is_linked=True, sound_cues=()):
    link = ClipLink(DIALOG.line_index, DIALOG.text) if is_linked else None
    transcript = RushTranscript(
        str(rush_folder / "day1.wav"),
        "en",
        1,
        1,
        (SubtitleSegment(1.0, 2.0, "Hello all."), SubtitleSegment(3.0, 4.0, "Hello all!")),
        (ClipMarks(link, TakeKind.GOOD), ClipMarks(link, TakeKind.BAD)),
    )
    return MontageInputs("Episode 1", (DIALOG,), (transcript,), {}, sound_cues)


def _door_cue(sound_folder):
    """A sound cue after the dialog with a 1.5 s sound to use."""
    door_path = sound_folder / "door.wav"
    soundfile.write(door_path, numpy.zeros(int(1.5 * 8000)), 8000)
    return MontageSoundCue(DIALOG.line_index + 2, "[Door]", (str(door_path),))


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
    montage_tab.takes_choices.kind_check_boxes[TakeKind.BAD].setChecked(False)
    assert "1 characters, 1 clips on 1 tracks" in montage_tab.status_label.text()
    reopened_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(reopened_tab)
    assert not reopened_tab.takes_choices.kind_check_boxes[TakeKind.BAD].isChecked()  # remembered


def test_each_kind_box_leaves_its_takes_out_and_no_box_leaves_nothing_to_generate(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))  # one good take and one bad take
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()

    montage_tab.takes_choices.kind_check_boxes[TakeKind.GOOD].setChecked(False)
    assert "1 characters, 1 clips on 1 tracks" in montage_tab.status_label.text()  # the bad take left
    montage_tab.takes_choices.kind_check_boxes[TakeKind.BAD].setChecked(False)
    assert not montage_tab.generate_button.isEnabled()  # nothing to write
    montage_tab.takes_choices.kind_check_boxes[TakeKind.IMPROVISATION].setChecked(
        False
    )  # no improvisation here: still nothing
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


def test_the_fades_of_the_settings_are_written_in_the_project(qtbot, tmp_path):
    save_clip_fade_seconds(0.4)
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    project_path = tmp_path / "montage.rpp"

    assert montage_tab.generate_reaper_project(project_path).clip_fade_seconds == 0.4
    assert "FADEIN 1 0.4 0 1 0 0 0" in project_path.read_text(encoding="utf-8")


def test_the_takes_the_sound_design_and_the_places_have_their_sections_and_the_button_comes_after_them(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    tab_layout = montage_tab.content_layout
    widget_order = [tab_layout.itemAt(index).widget() for index in range(tab_layout.count())]
    section_layouts = [tab_layout.itemAt(index).layout() for index in range(tab_layout.count())]
    rushes_section, sound_design_section = [layout for layout in section_layouts if layout is not None][:2]

    assert montage_tab.rushes_title_label.text() == "Rushes"
    assert rushes_section.indexOf(montage_tab.rushes_title_label) == 0
    assert sound_design_section.indexOf(montage_tab.sound_design_check_box) >= 0
    assert montage_tab.sound_design_check_box.text() == "Add"
    places_section = [layout for layout in section_layouts if layout is not None][2]
    assert places_section.indexOf(montage_tab.places_choices) >= 0 and montage_tab.places_title_label.text() == "Places"
    buttons_row = [layout for layout in section_layouts if layout is not None][3]  # Generate, then Open in Reaper
    assert section_layouts.index(buttons_row) > section_layouts.index(places_section)
    assert buttons_row.indexOf(montage_tab.generate_button) == 0
    assert buttons_row.indexOf(montage_tab.open_in_reaper_button) == 1
    assert montage_tab.status_label in widget_order


def test_the_sounds_to_use_are_added_by_default_and_counted(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path, sound_cues=(_door_cue(tmp_path),)))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    assert montage_tab.sound_design_check_box.isChecked()
    assert "1 characters, 3 clips on 3 tracks, of which 1 sounds" in montage_tab.status_label.text()

    project_path = tmp_path / "montage.rpp"
    montage_tab.generate_reaper_project(project_path)
    written_text = project_path.read_text(encoding="utf-8")
    assert 'NAME "Sound design"' in written_text and 'NAME "Sound 1"' in written_text
    assert "LENGTH 1.5" in written_text


def test_add_unchecked_leaves_the_sounds_out_and_is_the_setting(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path, sound_cues=(_door_cue(tmp_path),)))
    qtbot.addWidget(montage_tab)

    montage_tab.sound_design_check_box.setChecked(False)

    assert "1 characters, 2 clips on 2 tracks" in montage_tab.status_label.text()
    assert "sounds" not in montage_tab.status_label.text()
    assert not read_is_sound_design_added()
    save_is_sound_design_added(True)  # as from Settings ▸ General ▸ Edit and Mix
    montage_tab.refresh()
    assert montage_tab.sound_design_check_box.isChecked()


def test_sounds_alone_are_enough_to_generate(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path, is_linked=False, sound_cues=(_door_cue(tmp_path),)))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    assert montage_tab.generate_button.isEnabled()
    montage_tab.sound_design_check_box.setChecked(False)
    assert not montage_tab.generate_button.isEnabled()


def test_each_kind_has_its_track_color_next_to_its_check_box_and_it_is_written_in_the_project(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path, sound_cues=(_door_cue(tmp_path),)))
    qtbot.addWidget(montage_tab)
    tab_layout = montage_tab.content_layout
    rushes_section, sound_design_section = [
        tab_layout.itemAt(index).layout() for index in range(tab_layout.count()) if tab_layout.itemAt(index).layout()
    ][:2]
    assert rushes_section.indexOf(montage_tab.character_colors) >= 0
    assert sound_design_section.indexOf(montage_tab.sound_design_colors) >= 0
    for check_box, swatch in (
        (
            montage_tab.takes_choices.kind_check_boxes[TakeKind.GOOD],
            montage_tab.takes_choices.kind_swatches[TakeKind.GOOD],
        ),
        (
            montage_tab.takes_choices.kind_check_boxes[TakeKind.BAD],
            montage_tab.takes_choices.kind_swatches[TakeKind.BAD],
        ),
        (
            montage_tab.takes_choices.kind_check_boxes[TakeKind.IMPROVISATION],
            montage_tab.takes_choices.kind_swatches[TakeKind.IMPROVISATION],
        ),
    ):
        choices_layout = montage_tab.takes_choices.layout()
        assert _find_layout_holding(choices_layout, check_box) is _find_layout_holding(choices_layout, swatch)

    montage_tab.takes_choices.kind_swatches[TakeKind.BAD].color_menu.color_chosen.emit("#ff0000")
    project_path = tmp_path / "montage.rpp"
    montage_tab.generate_reaper_project(project_path)

    written_text = project_path.read_text(encoding="utf-8")
    assert re.search(r'NAME "Bad take 1"\n\s*ISBUS -?\d+ -?\d+\n\s*PEAKCOL 16777471\n', written_text)  # red chosen
    assert re.search(r'NAME "Good take 1"\n\s*ISBUS -?\d+ -?\d+\n\s*PEAKCOL 21274158\n', written_text)  # green
    assert read_montage_colors().bad_track == "#ff0000"


def _find_layout_holding(layout, widget):
    """The innermost layout, inside `layout`, that holds `widget` (None if none)."""
    for index in range(layout.count()):
        child_layout = layout.itemAt(index).layout()
        if child_layout is not None:
            found = _find_layout_holding(child_layout, widget)
            if found is not None:
                return found
    return layout if layout.indexOf(widget) >= 0 else None


def test_a_color_changed_in_the_settings_is_shown_when_the_tab_refreshes(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    save_montage_color("sound_track", "#00ff00")

    montage_tab.refresh()

    assert montage_tab.sound_design_colors.swatches["sound_track"].toolTip() == "#00ff00"


def test_plain_tracks_with_clips_colored_by_kind_are_written_and_the_choice_is_remembered(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()

    montage_tab.takes_choices.layout_radios[TakesLayout.COLORED_CLIPS].setChecked(True)
    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    written_text = (tmp_path / "montage.rpp").read_text(encoding="utf-8")
    assert 'NAME "JOE 1"' in written_text and 'NAME "JOE 2"' in written_text
    assert "Good take" not in written_text and 'NAME "Bad: Hello all."' in written_text
    assert written_text.count(" B\n") == 2  # each clip has its kind's color
    assert "1 characters, 2 clips on 2 tracks" in montage_tab.status_label.text()
    assert read_takes_layout() == TakesLayout.COLORED_CLIPS
    other_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(other_tab)
    assert other_tab.takes_choices.layout_radios[TakesLayout.COLORED_CLIPS].isChecked()


def test_a_track_per_rush_enables_the_other_clips_and_writes_one_track_with_every_clip(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    takes_choices = montage_tab.takes_choices
    assert not takes_choices.kind_check_boxes[TakeKind.BLOOPER].isEnabled()

    takes_choices.layout_radios[TakesLayout.TRACK_PER_RUSH].setChecked(True)
    assert takes_choices.kind_check_boxes[TakeKind.BLOOPER].isEnabled()
    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    written_text = (tmp_path / "montage.rpp").read_text(encoding="utf-8")
    assert 'NAME "JOE – day1"' in written_text and "Good take" not in written_text
    assert 'NAME "Good: Hello all."' in written_text and 'NAME "Bad: Hello all."' in written_text
    assert "1 characters, 2 clips on 1 tracks" in montage_tab.status_label.text()
    assert read_takes_layout() == TakesLayout.TRACK_PER_RUSH


def test_the_other_clips_count_only_with_a_track_per_rush(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    takes_choices = montage_tab.takes_choices

    takes_choices.kind_check_boxes[TakeKind.OUTTAKE].setChecked(True)
    assert not takes_choices.is_kind_included(TakeKind.OUTTAKE)  # a folder per kind places dialogs' takes
    takes_choices.layout_radios[TakesLayout.TRACK_PER_RUSH].setChecked(True)
    assert takes_choices.is_kind_included(TakeKind.OUTTAKE)


def test_a_written_project_is_announced_to_be_remembered(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)

    with qtbot.waitSignal(montage_tab.project_generated) as generated:
        montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    assert generated.args == [tmp_path / "montage.rpp"]


def test_open_in_reaper_appears_once_the_project_is_written_and_opens_it(qtbot, tmp_path, monkeypatch):
    opened_urls = []
    monkeypatch.setattr(
        "easy_saga.ui.episode.montage.open_in_reaper_button.QDesktopServices.openUrl",
        lambda url: opened_urls.append(url) or True,
    )
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    assert montage_tab.open_in_reaper_button.isHidden()

    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")
    assert not montage_tab.open_in_reaper_button.isHidden()
    montage_tab.open_in_reaper_button.click()

    assert [url.toLocalFile() for url in opened_urls] == [str(tmp_path / "montage.rpp")]


def test_open_in_reaper_warns_when_the_file_is_gone_or_nothing_opens_it(qtbot, tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warnings.append(text))
    monkeypatch.setattr(
        "easy_saga.ui.episode.montage.open_in_reaper_button.QDesktopServices.openUrl", lambda _url: False
    )
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    montage_tab.open_in_reaper_button.click()
    assert "is Reaper installed?" in warnings[-1]

    (tmp_path / "montage.rpp").unlink()
    montage_tab.open_in_reaper_button.click()
    assert "no longer exists" in warnings[-1]
    assert montage_tab.open_in_reaper_button.isHidden()


def test_a_generated_project_is_backed_up_in_the_easy_saga_project_once_it_is_saved(qtbot, tmp_path):
    montage_tab = MontageTab(lambda: replace(_inputs(tmp_path), episode_id="e1"))
    qtbot.addWidget(montage_tab)
    montage_tab.generate_reaper_project(tmp_path / "unsaved.rpp")  # no Easy Saga project folder yet: no copy
    assert not (tmp_path / "saga").exists()

    montage_tab.set_project_folder(tmp_path / "saga")
    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    (backup,) = list_project_backups(tmp_path / "saga", "e1", tmp_path / "montage.rpp")
    assert backup.path.read_text(encoding="utf-8") == (tmp_path / "montage.rpp").read_text(encoding="utf-8")


def test_a_montage_generated_again_is_suggested_as_the_next_version_beside_the_first(qtbot, tmp_path, monkeypatch):
    montage_folder = tmp_path / "montages"
    montage_folder.mkdir()
    QSettings().setValue(LAST_MONTAGE_FOLDER_SETTING, str(montage_folder))
    montage_tab = MontageTab(lambda: _inputs(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    asked_paths = []
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda _parent, _caption, path, _filter: asked_paths.append(path) or (path, "")
    )

    for _version in range(3):
        montage_tab.generate_button.click()

    assert [Path(path).name for path in asked_paths] == ["Episode 1.rpp", "Episode 1_v2.rpp", "Episode 1_v3.rpp"]
    assert {Path(path).parent for path in asked_paths} == {montage_folder}


def test_the_characters_plugins_go_on_their_folder_only_when_the_box_is_checked(qtbot, tmp_path):
    reaeq = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
    montage_tab = MontageTab(lambda: replace(_inputs(tmp_path), folder_plugins={("c1", ""): (reaeq,)}))
    qtbot.addWidget(montage_tab)
    montage_tab.set_recording_setups(EpisodeRecordingSetups((ProjectCharacter("c1", "Joe", script_names=("JOE",)),)))
    assert montage_tab.plugins_check_box.isChecked()  # checked at first

    montage_tab.generate_reaper_project(tmp_path / "with.rpp")
    montage_tab.plugins_check_box.setChecked(False)
    montage_tab.generate_reaper_project(tmp_path / "without.rpp")

    assert '<VST "VST: ReaEQ (Cockos)"' in (tmp_path / "with.rpp").read_text(encoding="utf-8")
    assert "<FXCHAIN" not in (tmp_path / "without.rpp").read_text(encoding="utf-8")
    assert not read_is_plugins_on_folders()  # remembered


def test_a_chosen_preset_is_written_and_a_missing_one_is_said(qtbot, tmp_path):
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_reaeq_presets(tmp_path / "REAPER")))
    reaeq = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
    chains = {("c1", ""): (replace(reaeq, preset_name="stock - Mud Free"), replace(reaeq, preset_name="Gone"))}
    montage_tab = MontageTab(lambda: replace(_inputs(tmp_path), folder_plugins=chains))
    qtbot.addWidget(montage_tab)
    montage_tab.set_recording_setups(EpisodeRecordingSetups((ProjectCharacter("c1", "Joe", script_names=("JOE",)),)))

    montage_tab.generate_reaper_project(tmp_path / "montage.rpp")

    written_text = (tmp_path / "montage.rpp").read_text(encoding="utf-8")
    assert written_text.count('PRESETNAME "stock - Mud Free"') == 1 and "Gone" not in written_text
    assert (
        "Presets not found in Reaper's folder (default settings used): ReaEQ: Gone" in montage_tab.status_label.text()
    )


def _inputs_with_places(rush_folder):
    """The dialog (line 2) in the Taverne (line 1), whose container gets a reverb."""
    reverb = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb")
    return replace(
        _inputs(rush_folder),
        places=(MontagePlace("taverne", "Taverne", (reverb,)),),
        place_lines=PlaceLines({1: "taverne"}, (0,)),
    )


def test_the_places_are_asked_once_then_their_containers_are_written(qtbot, tmp_path, monkeypatch):
    montage_tab = MontageTab(lambda: _inputs_with_places(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    questions = []

    def answer(_parent, _title, question, items, _current, _editable):
        questions.append(question.splitlines()[0])
        return items[0], True  # the first choice: a track per place, then a send heard only in its place

    monkeypatch.setattr(QInputDialog, "getItem", answer)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: (str(tmp_path / "places.rpp"), ""))
    assert "1 places" in montage_tab.status_label.text()

    montage_tab.generate_button.click()
    montage_tab.generate_button.click()  # remembered: not asked again

    assert questions == ["How should the places be laid out?", "How do the voices reach each place?"]
    assert read_places_layout() == PlacesLayout.TRACK_PER_PLACE
    project_text = (tmp_path / "places.rpp").read_text(encoding="utf-8")
    assert '<CONTAINER Container "Taverne"' in project_text and "AUXRECV 0" in project_text
    assert '<PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"' in project_text


def test_cancelling_the_places_question_writes_nothing(qtbot, tmp_path, monkeypatch):
    montage_tab = MontageTab(lambda: _inputs_with_places(tmp_path))
    qtbot.addWidget(montage_tab)
    montage_tab.refresh()
    monkeypatch.setattr(QInputDialog, "getItem", lambda *_arguments: ("", False))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: (str(tmp_path / "places.rpp"), ""))

    montage_tab.generate_button.click()

    assert not (tmp_path / "places.rpp").exists() and read_places_layout() is None
