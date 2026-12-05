"""Edit and Mix ▸ Ongoing: a Reaper project dropped, its other tracks' kinds, then tidied with a backup in the project.

What the tidying does to the tracks is tested in `test_reaper_project_tidying.py`; here, the tab's wiring: the
project read, the kinds listed and chosen, the backup, the result written where the user chose, the questions."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from easy_saga.core.episode.montage.montage_model import (
    MontageClip,
    MontageFolder,
    MontagePlace,
    MontagePlan,
    MontageTrack,
)
from easy_saga.core.episode.montage.reaper_backups import back_up_reaper_project
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project
from easy_saga.core.episode.montage.reaper_project_tidying import REAPER_BACKUPS_FOLDER_NAME, TrackKind
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.montage_settings import read_is_new_project_created_when_tidying
from easy_saga.ui.episode.montage import reaper_tidying_flow
from easy_saga.ui.episode.montage.montage_tab import MontageInputs
from easy_saga.ui.episode.montage.ongoing_montage_tab import OngoingMontageTab
from easy_saga.ui.main_window import MainWindow
from place_fixtures import DIALOGS, PLACE_LINES, SCRIPT_PLACES, generate_places_project, swap_the_clips


def _clip(position):
    return MontageClip("/rushes/day1.wav", 0.0, 2.0, position, 0.0, f"at {position:g}")


def _write_project(folder: Path) -> Path:
    """Joe's clips on three tracks (one per time), then a sound design folder and a lone "Rain" track."""
    good_takes = MontageFolder(
        "Good take",
        tracks=(
            MontageTrack("Good take 1", (_clip(0),)),
            MontageTrack("Good take 2", (_clip(4),)),
            MontageTrack("Good take 3", (_clip(8),)),
        ),
    )
    sound_design = MontageFolder("Bruitages", tracks=(MontageTrack("Door", (_clip(1),)),))
    characters = MontageFolder("Characters", (MontageFolder("Joe", (good_takes,)),))
    plan = MontagePlan(characters, 0.25, sound_design)
    project_text = write_reaper_project(plan)
    project_path = folder / "Episode 1.rpp"
    rain = "  <TRACK\n    NAME Rain\n    ISBUS 0 0\n  >\n"
    project_path.write_text(project_text[: project_text.rindex(">")] + rain + ">\n", encoding="utf-8")
    return project_path


def _build_tab(qtbot, project_folder: Path | None) -> OngoingMontageTab:
    ongoing_tab = OngoingMontageTab(lambda: MontageInputs("Episode 1", (), (), {}, episode_id="e1"))
    qtbot.addWidget(ongoing_tab)
    ongoing_tab.set_recording_setups(EpisodeRecordingSetups((ProjectCharacter("c1", "Joe"),)))
    ongoing_tab.set_project_folder(project_folder)
    return ongoing_tab


def _track_names(project_path: Path) -> list[str]:
    return [track.name for track in read_reaper_project(project_path.read_text(encoding="utf-8")).tracks]


def test_a_dropped_project_lists_its_tracks_with_their_kind_and_the_characters_found(qtbot, tmp_path):
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")

    ongoing_tab.drop.files_dropped.emit([_write_project(tmp_path)])

    assert ongoing_tab.file_label.text() == str(tmp_path / "Episode 1.rpp")
    assert ongoing_tab.tracks_table.list_shown_rows() == [
        ["Characters", "None"],
        ["Joe", "Character"],
        ["Bruitages", "Sound design"],
        ["Door", "None"],
        ["Rain", "None"],
    ]
    assert ongoing_tab.characters_label.text() == "Characters found (1): Joe"
    assert ongoing_tab.tidy_button.isEnabled()


def test_character_is_given_to_the_folders_chosen_then_tidied_and_may_be_remembered(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    project_path = _write_project(tmp_path)
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.set_recording_setups(EpisodeRecordingSetups())  # Joe is unknown: found by the Characters folder
    ongoing_tab.open_reaper_project(project_path)
    assert ongoing_tab.characters_label.text() == "Characters found (1): Joe"
    kind_column = ongoing_tab.tracks_table.columns[1]
    bruitages_and_rain = [row for row in _list_rows(ongoing_tab) if row.track.name in ("Bruitages", "Rain")]
    assert "Character" in [choice.text for choice in kind_column.choices.list_choices(bruitages_and_rain[0])]
    assert "Character" not in [choice.text for choice in kind_column.choices.list_choices(bruitages_and_rain[1])]

    kind_column.choices.choose_rows(bruitages_and_rain, TrackKind.CHARACTER)  # Rain, a plain track, stays as it was

    assert ongoing_tab.tracks_table.list_shown_rows()[-2:] == [["Bruitages", "Character"], ["Rain", "None"]]
    with qtbot.waitSignal(ongoing_tab.track_kinds_saved) as saved:
        ongoing_tab.tidy()
    assert _track_names(project_path)[-3:] == ["Bruitages", "Bruitages 1", "Rain"]  # Rain: no kind, left as it is
    assert saved.args == [(("bruitages", "character"),)]


def test_without_a_saved_project_nothing_can_be_tidied(qtbot, tmp_path):
    ongoing_tab = _build_tab(qtbot, None)

    ongoing_tab.open_reaper_project(_write_project(tmp_path))

    assert not ongoing_tab.tidy_button.isEnabled()
    assert "Save the Easy Saga project first" in ongoing_tab.tidy_button.toolTip()


def test_tidying_backs_up_then_edits_the_original(qtbot, tmp_path):
    project_path = _write_project(tmp_path)
    original_text = project_path.read_text(encoding="utf-8")
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.open_reaper_project(project_path)

    outcome = ongoing_tab.tidy()

    assert _track_names(project_path) == ["Characters", "Joe", "Joe 1", "Bruitages", "Door", "Rain"]
    backups = list((tmp_path / "saga" / REAPER_BACKUPS_FOLDER_NAME / "e1").iterdir())
    assert backups == [outcome.backup_path] and backups[0].read_text(encoding="utf-8") == original_text
    assert "2 clips moved, 2 tracks and 1 folders removed." in ongoing_tab.status_label.text()


def test_a_new_project_leaves_the_original_as_it_was_and_is_the_setting(qtbot, tmp_path):
    project_path = _write_project(tmp_path)
    original_text = project_path.read_text(encoding="utf-8")
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.open_reaper_project(project_path)

    ongoing_tab.new_project_radio.setChecked(True)
    with qtbot.waitSignal(ongoing_tab.project_written) as written:
        outcome = ongoing_tab.tidy()

    assert written.args == [outcome.written_path]  # listed with the generated projects
    assert read_is_new_project_created_when_tidying()
    assert project_path.read_text(encoding="utf-8") == original_text
    assert outcome.written_path == tmp_path / "Episode 1 tidied.rpp"
    assert ongoing_tab.file_label.text() == str(outcome.written_path)


def test_kinds_chosen_for_several_rows_are_tidied_and_may_be_remembered(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    project_path = _write_project(tmp_path)
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.open_reaper_project(project_path)
    kind_column = ongoing_tab.tracks_table.columns[1]
    door_and_rain = [row for row in _list_rows(ongoing_tab) if row.track.name in ("Door", "Rain")]

    kind_column.choices.choose_rows(door_and_rain, TrackKind.AMBIANCE)
    ongoing_tab.kind_check_boxes[TrackKind.AMBIANCE].setChecked(True)
    with qtbot.waitSignal(ongoing_tab.track_kinds_saved) as saved:
        ongoing_tab.tidy()

    assert _track_names(project_path)[-2:] == ["Bruitages", "Door 1"]  # Rain, without a clip, is removed
    assert saved.args == [(("door", "ambiance"), ("rain", "ambiance"))]


def test_a_missing_kind_is_said_until_a_track_has_it(qtbot, tmp_path):
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.open_reaper_project(_write_project(tmp_path))

    ongoing_tab.kind_check_boxes[TrackKind.MUSIC].setChecked(True)

    assert not ongoing_tab.kinds_hint_label.isHidden()
    assert "Music" in ongoing_tab.kinds_hint_label.text()


def test_tracks_with_effects_are_asked_about_and_cancelling_writes_nothing(qtbot, tmp_path, monkeypatch):
    project_path = _write_project(tmp_path)
    with_effect = project_path.read_text(encoding="utf-8").replace(
        'NAME "Good take 3"', 'NAME "Good take 3"\n    <FXCHAIN\n      <JS gain\n      >\n    >'
    )
    project_path.write_text(with_effect, encoding="utf-8")
    asked = []
    monkeypatch.setattr(reaper_tidying_flow, "ask_kept_tracks", lambda _parent, tracks: asked.extend(tracks))
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.open_reaper_project(project_path)

    assert ongoing_tab.tidy() is None

    assert [track.name for track in asked] == ["Good take 3"]
    assert project_path.read_text(encoding="utf-8") == with_effect


def test_the_project_gives_its_folder_and_remembers_the_kinds_for_every_episode(qtbot, tmp_path):
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)
    window.project_controller.save(tmp_path / "Ma saga.esaga")
    ongoing_tab = window.episode_pages.get_episode_page(0).montage_section.ongoing_tab

    ongoing_tab.track_kinds_saved.emit((("rain", "ambiance"),))

    assert window.project_controller.get_project().reaper_track_kinds == (("rain", "ambiance"),)
    window.episode_pages.add_new_episode()
    new_tab = window.episode_pages.get_episode_page(1).montage_section.ongoing_tab
    new_tab.open_reaper_project(_write_project(tmp_path))
    assert new_tab.tracks_table.list_shown_rows()[-1] == ["Rain", "Ambiance"]
    assert new_tab.tidy_button.isEnabled()  # the project is saved: the backup has a place


def _list_rows(ongoing_tab):
    rows = []
    pending = list(ongoing_tab.tracks_table.rows)
    while pending:
        row = pending.pop(0)
        rows.append(row)
        pending[:0] = row.children
    return rows


def test_browse_points_the_list_to_where_a_missing_project_is_now_and_opens_it(qtbot, tmp_path, monkeypatch):
    moved_path = _write_project(tmp_path)
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(moved_path), ""))
    relocations = []
    ongoing_tab.project_relocated.connect(lambda old, new: relocations.append((old, new)))

    ongoing_tab.generated_projects.reconnect_requested.emit(tmp_path / "gone" / "Episode 1.rpp")

    assert relocations == [(tmp_path / "gone" / "Episode 1.rpp", moved_path)]
    assert ongoing_tab.file_label.text() == str(moved_path)


def test_a_backup_is_restored_where_the_project_was_and_stays_as_it_is(qtbot, tmp_path):
    project_path = _write_project(tmp_path)
    original_text = project_path.read_text(encoding="utf-8")
    backup_path = back_up_reaper_project(tmp_path / "saga", "e1", project_path, datetime(2026, 12, 1, 9, 0))
    project_path.unlink()
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    (backup,) = ongoing_tab.generated_projects.find_backups(project_path)
    relocations = []
    ongoing_tab.project_relocated.connect(lambda old, new: relocations.append((old, new)))

    ongoing_tab.generated_projects.restore_requested.emit(project_path, backup)

    assert project_path.read_text(encoding="utf-8") == original_text
    assert backup_path.read_text(encoding="utf-8") == original_text
    assert relocations == [(project_path, project_path)]
    assert ongoing_tab.file_label.text() == str(project_path)


def test_restoring_over_a_project_still_there_asks_first_and_backs_it_up(qtbot, tmp_path, monkeypatch):
    project_path = _write_project(tmp_path)
    back_up_reaper_project(tmp_path / "saga", "e1", project_path, datetime(2026, 12, 1, 9, 0))
    project_path.write_text("changed since", encoding="utf-8")
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    backups = ongoing_tab.generated_projects.find_backups(project_path)
    questions = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: questions.append(args[2]) or QMessageBox.StandardButton.No
    )

    ongoing_tab.generated_projects.restore_requested.emit(project_path, backups[0])
    assert project_path.read_text(encoding="utf-8") == "changed since"  # the user said no
    assert "Replace Episode 1.rpp" in questions[0]

    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    ongoing_tab.generated_projects.restore_requested.emit(project_path, backups[0])

    assert project_path.read_text(encoding="utf-8") != "changed since"
    kept_texts = [
        backup.path.read_text(encoding="utf-8") for backup in ongoing_tab.generated_projects.find_backups(project_path)
    ]
    assert "changed since" in kept_texts  # the project as it was, backed up first


def test_a_project_dragged_from_the_list_and_dropped_on_the_tab_opens_there(qtbot, tmp_path):
    project_path = _write_project(tmp_path)
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    ongoing_tab.resize(800, 600)
    ongoing_tab.show()
    ongoing_tab.set_generated_projects((str(project_path),))
    projects_table = ongoing_tab.generated_projects.projects_table
    mime_data = projects_table.row_drag.build_mime_data(projects_table.rows)
    drop_point = QPointF(ongoing_tab.rect().center())
    actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

    QApplication.sendEvent(
        ongoing_tab,
        QDragEnterEvent(drop_point, actions, mime_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier),
    )
    QApplication.sendEvent(
        ongoing_tab,
        QDropEvent(drop_point, actions, mime_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier),
    )

    assert ongoing_tab.file_label.text() == str(project_path)
    assert _track_names(project_path)[0] == "Characters"


def test_the_places_automation_moves_to_the_dialogs_new_times_on_its_own_button(qtbot, tmp_path):
    project_path = tmp_path / "Episode 1.rpp"
    project_path.write_text(
        swap_the_clips(generate_places_project()), encoding="utf-8"
    )  # the user put Forêt's dialog first
    places = tuple(MontagePlace(place.key, place.name) for place in SCRIPT_PLACES)
    ongoing_tab = OngoingMontageTab(
        lambda: MontageInputs("Episode 1", DIALOGS, (), {}, episode_id="e1", places=places, place_lines=PLACE_LINES)
    )
    qtbot.addWidget(ongoing_tab)
    ongoing_tab.set_project_folder(tmp_path / "saga")
    assert not ongoing_tab.move_places_button.isEnabled()  # no project yet

    ongoing_tab.open_reaper_project(project_path)
    assert ongoing_tab.move_places_button.isEnabled() and ongoing_tab.tidy_button.isEnabled()
    move = ongoing_tab.move_places_automation()

    assert move.moved_place_names == ("Taverne", "Forêt")
    assert "PT 3.00000000 0 1" in project_path.read_text(encoding="utf-8")  # the Taverne plays from 3 s now
    assert ongoing_tab.status_label.text().startswith("Places' automation moved: Taverne, Forêt.")
    assert list((tmp_path / "saga" / REAPER_BACKUPS_FOLDER_NAME / "e1").iterdir())  # backed up first


def test_a_project_without_place_containers_has_no_automation_to_move(qtbot, tmp_path):
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")

    ongoing_tab.open_reaper_project(_write_project(tmp_path))

    assert ongoing_tab.tidy_button.isEnabled() and not ongoing_tab.move_places_button.isEnabled()


def test_open_in_reaper_opens_the_project_open_in_the_tab(qtbot, tmp_path, monkeypatch):
    opened_urls = []
    monkeypatch.setattr(
        "easy_saga.ui.episode.montage.open_in_reaper_button.QDesktopServices.openUrl",
        lambda url: opened_urls.append(url) or True,
    )
    ongoing_tab = _build_tab(qtbot, tmp_path / "saga")
    assert ongoing_tab.open_in_reaper_button.isHidden()  # no project yet

    ongoing_tab.open_reaper_project(_write_project(tmp_path))
    assert not ongoing_tab.open_in_reaper_button.isHidden()
    ongoing_tab.open_in_reaper_button.click()

    assert [url.toLocalFile() for url in opened_urls] == [str(tmp_path / "Episode 1.rpp")]
