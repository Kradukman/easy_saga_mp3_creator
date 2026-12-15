"""View ▸ Sound library…: folders added (button or drop), scanned, remembered, listed with their sounds."""

from pathlib import Path

import numpy
import pytest
import soundfile
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import QFileDialog, QWidget

from easy_saga.ui.application.sound_library.library_folders_setting import (
    add_library_folder,
    list_library_folders,
    remove_library_folder,
)
from easy_saga.ui.application.sound_library.sound_library_window import SoundLibraryWindow

needs_sound_output = pytest.mark.skipif(not QMediaDevices.audioOutputs(), reason="no sound output on this machine")


def _write_files(root, *relative_paths):
    for relative_path in relative_paths:
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"1234")


def _build_window(qtbot) -> SoundLibraryWindow:
    parent = QWidget()
    qtbot.addWidget(parent)
    window = SoundLibraryWindow(parent)
    window.test_parent = parent  # kept alive with the window (Qt deletes a window with its parent)
    window.show_window()
    qtbot.waitUntil(lambda: not window.is_scanning())
    return window


def _build_file_data(*file_paths):
    file_data = QMimeData()
    file_data.setUrls([QUrl.fromLocalFile(str(file_path)) for file_path in file_paths])
    return file_data


def _event_arguments(file_data):
    return (
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        file_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _select_folder_item(window, *names):
    """Select the tree item reached by these folder names (the first one is a library folder)."""
    tree = window.folder_tree
    item = next(
        tree.topLevelItem(i) for i in range(tree.topLevelItemCount()) if tree.topLevelItem(i).text(0) == names[0]
    )
    for name in names[1:]:
        item = next(item.child(i) for i in range(item.childCount()) if item.child(i).text(0) == name)
    tree.setCurrentItem(item)


def test_added_folder_is_scanned_listed_and_remembered(qtbot, tmp_path, monkeypatch):
    _write_files(tmp_path, "Sons/door.wav", "Sons/Impacts/hit.wav", "Sons/Impacts/Metal/clang.flac")
    window = _build_window(qtbot)
    assert window.summary_label.text() == "No folder yet: add one, or drop one here."
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_arguments: str(tmp_path / "Sons"))
    window.add_folder_button.click()
    qtbot.waitUntil(lambda: not window.is_scanning())
    root_item = window.folder_tree.topLevelItem(0)
    assert (root_item.text(0), root_item.text(1)) == ("Sons", "3")
    assert window.summary_label.text() == "Folders: 3 · Sounds: 3 · Analysed: 0"
    assert list_library_folders() == [tmp_path / "Sons"]

    _select_folder_item(window, "Sons", "Impacts")
    assert window.sound_list.list_shown_names() == ["clang.flac", "hit.wav"]
    _select_folder_item(window, "Sons", "Impacts", "Metal")
    assert window.sound_list.list_shown_names() == ["clang.flac"]

    reopened_window = _build_window(qtbot)
    assert reopened_window.folder_tree.topLevelItem(0).text(1) == "3"


def test_drop_of_a_folder_and_of_an_audio_file_adds_their_folders(qtbot, tmp_path):
    _write_files(tmp_path, "Ambiances/rain.wav", "Foley/steps.mp3")
    window = _build_window(qtbot)
    file_data = _build_file_data(tmp_path / "Ambiances", tmp_path / "Foley" / "steps.mp3")  # kept alive for the event
    drag_enter = QDragEnterEvent(*_event_arguments(file_data))
    window.drop_watcher.eventFilter(window, drag_enter)
    assert drag_enter.isAccepted()
    window.drop_watcher.eventFilter(window.sound_list.viewport(), QDropEvent(*_event_arguments(file_data)))
    qtbot.waitUntil(lambda: not window.is_scanning())
    assert list_library_folders() == [tmp_path / "Ambiances", tmp_path / "Foley"]
    assert window.summary_label.text() == "Folders: 2 · Sounds: 2 · Analysed: 0"


def test_selected_sounds_are_dragged_out_as_copies_and_refused_by_the_library_itself(qtbot, tmp_path):
    _write_files(tmp_path, "Sons/b.wav", "Sons/a.wav", "Sons/c.wav", "Sons/Sub/d.wav")
    add_library_folder(tmp_path / "Sons" / "Sub")
    window = _build_window(qtbot)
    window.add_folders([tmp_path / "Sons"])
    qtbot.waitUntil(lambda: not window.is_scanning())
    _select_folder_item(window, "Sons")
    sound_list = window.sound_list
    assert sound_list.dragEnabled()
    assert sound_list.model().supportedDragActions() == Qt.DropAction.CopyAction  # never moved

    items = [sound_list.topLevelItem(row) for row in (1, 0)]
    sound_data = sound_list.mimeData(items)
    assert [Path(url.toLocalFile()) for url in sound_data.urls()] == [
        tmp_path / "Sons" / "a.wav",
        tmp_path / "Sons" / "b.wav",
    ]
    for drop_place in (window, sound_list.viewport()):
        drag_enter = QDragEnterEvent(*_event_arguments(sound_data))
        window.drop_watcher.eventFilter(drop_place, drag_enter)
        assert not drag_enter.isAccepted()
    remove_library_folder(tmp_path / "Sons")
    window.drop_watcher.eventFilter(window, QDropEvent(*_event_arguments(sound_data)))
    assert list_library_folders() == []


def test_drop_of_another_file_is_refused(qtbot, tmp_path):
    _write_files(tmp_path, "Sons/a.wav", "notes.txt")
    window = _build_window(qtbot)
    file_data = _build_file_data(tmp_path / "Sons", tmp_path / "notes.txt")
    drag_enter = QDragEnterEvent(*_event_arguments(file_data))
    window.drop_watcher.eventFilter(window, drag_enter)
    assert not drag_enter.isAccepted()
    window.drop_watcher.eventFilter(window, QDropEvent(*_event_arguments(file_data)))
    assert list_library_folders() == []


def test_remove_takes_the_selected_folder_out(qtbot, tmp_path):
    _write_files(tmp_path, "A/a.wav", "B/b.wav")
    add_library_folder(tmp_path / "A")
    add_library_folder(tmp_path / "B")
    window = _build_window(qtbot)
    assert not window.remove_folder_button.isEnabled()
    _select_folder_item(window, "A")
    assert window.remove_folder_button.isEnabled()
    window.remove_folder_button.click()
    assert list_library_folders() == [tmp_path / "B"]
    assert window.folder_tree.topLevelItemCount() == 1
    assert window.summary_label.text() == "Folders: 1 · Sounds: 1 · Analysed: 0"


def test_rescan_finds_new_sounds_and_keeps_the_selection(qtbot, tmp_path):
    _write_files(tmp_path, "Sons/Sub/a.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select_folder_item(window, "Sons", "Sub")
    _write_files(tmp_path, "Sons/Sub/b.wav")
    window.rescan_button.click()
    qtbot.waitUntil(lambda: not window.is_scanning())
    assert window.folder_tree.get_selected_path() == tmp_path / "Sons" / "Sub"
    assert window.sound_list.list_shown_names() == ["a.wav", "b.wav"]


def test_library_folders_are_kept_once_and_missing_ones_forgotten(tmp_path):
    for folder_name in ("Sons/Impacts", "Other"):
        (tmp_path / folder_name).mkdir(parents=True)
    assert add_library_folder(tmp_path / "Sons" / "Impacts")
    assert add_library_folder(tmp_path / "Sons")  # holds the first one: replaces it
    assert not add_library_folder(tmp_path / "Sons" / "Impacts")  # already inside a library folder
    assert add_library_folder(tmp_path / "Other")
    assert list_library_folders() == [tmp_path / "Sons", tmp_path / "Other"]
    (tmp_path / "Other").rmdir()
    assert list_library_folders() == [tmp_path / "Sons"]
    remove_library_folder(tmp_path / "Sons")
    assert list_library_folders() == []


def _write_sound(path, seconds=1.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(str(path), numpy.zeros(int(48000 * seconds), dtype="float32"), 48000)


def _click_sound(window, name):
    item = next(
        window.sound_list.topLevelItem(i)
        for i in range(window.sound_list.topLevelItemCount())
        if window.sound_list.topLevelItem(i).text(0) == name
    )
    window.sound_list.setCurrentItem(item)
    return item


def test_a_clicked_sound_is_loaded_in_the_player(qtbot, tmp_path):
    _write_sound(tmp_path / "Sons" / "door.wav", 2.0)
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    assert window.player.file_name_label.text() == "No sound selected"
    _select_folder_item(window, "Sons")
    _click_sound(window, "door.wav")
    qtbot.waitUntil(window.player.is_loaded)
    assert window.player.get_audio_path() == tmp_path / "Sons" / "door.wav"
    assert not window.player.playback.is_playing()  # auto play is off by default


@needs_sound_output
def test_double_click_auto_play_and_space_play(qtbot, tmp_path):
    for name in ("door.wav", "rain.wav"):
        _write_sound(tmp_path / "Sons" / name, 3.0)
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select_folder_item(window, "Sons")
    door_item = _click_sound(window, "door.wav")
    window.sound_list.itemDoubleClicked.emit(door_item, 0)
    qtbot.waitUntil(window.player.playback.is_playing)
    qtbot.keyClick(window.sound_list, Qt.Key.Key_Space)
    assert not window.player.playback.is_playing()

    window.auto_play_checkbox.setChecked(True)
    _click_sound(window, "rain.wav")
    qtbot.waitUntil(window.player.playback.is_playing)
    assert window.player.get_audio_path().name == "rain.wav"
    window.hide()
    assert not window.player.playback.is_playing()
    assert _build_window(qtbot).auto_play_checkbox.isChecked()  # remembered


def test_the_players_volume_changes_are_kept_with_the_sound(qtbot, tmp_path):
    _write_sound(tmp_path / "Sons" / "door.wav", 2.0)
    _write_sound(tmp_path / "Sons" / "rain.wav", 2.0)
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select_folder_item(window, "Sons")
    _click_sound(window, "door.wav")
    qtbot.waitUntil(window.player.is_loaded)
    window.player.waveform_view.gain_change_requested.emit(0.0, 2.0, -6.0, True)

    _click_sound(window, "rain.wav")
    qtbot.waitUntil(lambda: window.player.is_loaded() and window.player.get_audio_path().name == "rain.wav")
    assert not window.player.volume.rush_gain.is_changed()
    _click_sound(window, "door.wav")
    qtbot.waitUntil(lambda: window.player.is_loaded() and window.player.get_audio_path().name == "door.wav")
    assert window.player.volume.rush_gain.passages[0].gain_db == -6.0

    window.content.save_now()
    reopened_window = _build_window(qtbot)
    _select_folder_item(reopened_window, "Sons")
    _click_sound(reopened_window, "door.wav")
    qtbot.waitUntil(reopened_window.player.is_loaded)
    assert reopened_window.player.volume.rush_gain.passages[0].gain_db == -6.0
