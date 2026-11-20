"""The Rushes tab: several rushes, one block each (waveform, information, controller), added by drop or dialog."""

import numpy
import pytest
import soundfile
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

from easy_saga.ui.episode.rushes.rushes_tab import RushesTab

SAMPLE_RATE = 48000


def _write_rush(audio_path, seconds=2.0):
    samples = (0.5 * numpy.sin(numpy.linspace(0, 2000, int(SAMPLE_RATE * seconds)))).astype("float32")
    soundfile.write(str(audio_path), samples, SAMPLE_RATE)
    return audio_path


def _build_file_data(*file_paths):
    file_data = QMimeData()
    file_data.setUrls([QUrl.fromLocalFile(str(file_path)) for file_path in file_paths])
    return file_data


def _build_drag_enter(file_data):
    return QDragEnterEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, file_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _build_drop(file_data):
    return QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, file_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _drop_rushes(qtbot, rushes_tab, *audio_paths, drop_widget=None):
    """Drop the files and wait until every block is read."""
    file_data = _build_file_data(*audio_paths)  # kept alive: the event only points to it
    rushes_tab.loading.eventFilter(drop_widget or rushes_tab, _build_drop(file_data))
    qtbot.waitUntil(lambda: all(block.is_loaded() for block in rushes_tab.blocks), timeout=10000)


def _build_tab(qtbot, rush_paths=()):
    rushes_tab = RushesTab(rush_paths)
    qtbot.addWidget(rushes_tab)
    rushes_tab.resize(800, 600)
    return rushes_tab


def _block_names(rushes_tab):
    return [block.file_name_label.text() for block in rushes_tab.blocks]


def test_empty_tab_shows_how_to_bring_rushes(qtbot):
    rushes_tab = _build_tab(qtbot)
    assert "Drop audio files" in rushes_tab.hint_label.text()
    assert not rushes_tab.hint_label.isHidden()
    assert rushes_tab.scroll_area.isHidden()


def test_drag_of_audio_files_is_accepted_others_are_refused(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    wav_path = _write_rush(tmp_path / "take.wav")
    flac_path = _write_rush(tmp_path / "take.flac")
    text_path = tmp_path / "notes.txt"
    text_path.write_text("hello")

    audio_data = _build_file_data(wav_path, flac_path)
    audio_drag = _build_drag_enter(audio_data)
    rushes_tab.loading.eventFilter(rushes_tab, audio_drag)
    assert audio_drag.isAccepted()
    assert rushes_tab.property("dropTarget")

    mixed_data = _build_file_data(wav_path, text_path)
    mixed_drag = _build_drag_enter(mixed_data)
    rushes_tab.loading.eventFilter(rushes_tab, mixed_drag)
    assert not mixed_drag.isAccepted()


def test_a_dropped_rush_gets_a_block_with_its_name_rate_duration_and_waveform(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    audio_path = _write_rush(tmp_path / "scene_1.flac")

    with qtbot.waitSignal(rushes_tab.rushes_changed):
        _drop_rushes(qtbot, rushes_tab, audio_path)

    block = rushes_tab.blocks[0]
    assert rushes_tab.get_rush_paths() == (str(audio_path),)
    assert block.file_name_label.text() == "scene_1.flac"
    assert block.status_label.text() == "48 kHz"
    assert block.transport_bar.duration_label.text() == "/ 00:00:02.000"
    assert not block.waveform_view.isHidden()
    assert rushes_tab.hint_label.isHidden()


def test_a_second_drop_adds_a_second_block_and_an_open_file_is_not_added_twice(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    first_path = _write_rush(tmp_path / "first.wav")
    second_path = _write_rush(tmp_path / "second.ogg", seconds=1.0)
    _drop_rushes(qtbot, rushes_tab, first_path)

    _drop_rushes(qtbot, rushes_tab, second_path, drop_widget=rushes_tab.blocks[0].waveform_view.viewport())
    _drop_rushes(qtbot, rushes_tab, first_path)

    assert _block_names(rushes_tab) == ["first.wav", "second.ogg"]
    assert rushes_tab.get_rush_paths() == (str(first_path), str(second_path))


def test_several_files_dropped_at_once_keep_their_order(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    audio_paths = [_write_rush(tmp_path / f"take_{index}.wav", seconds=0.5) for index in range(3)]

    _drop_rushes(qtbot, rushes_tab, *audio_paths)

    assert _block_names(rushes_tab) == ["take_0.wav", "take_1.wav", "take_2.wav"]


def test_the_remove_button_takes_the_rush_out_of_the_episode(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    first_path = _write_rush(tmp_path / "first.wav")
    second_path = _write_rush(tmp_path / "second.wav")
    _drop_rushes(qtbot, rushes_tab, first_path, second_path)

    with qtbot.waitSignal(rushes_tab.rushes_changed):
        rushes_tab.blocks[0].remove_button.click()

    assert _block_names(rushes_tab) == ["second.wav"]
    assert rushes_tab.get_rush_paths() == (str(second_path),)
    assert first_path.exists()  # the file itself is kept

    rushes_tab.blocks[0].remove_button.click()
    assert rushes_tab.get_rush_paths() == ()
    assert not rushes_tab.hint_label.isHidden()


def test_unreadable_file_is_reported_and_its_block_goes_away(qtbot, tmp_path, monkeypatch):
    rushes_tab = _build_tab(qtbot)
    good_path = _write_rush(tmp_path / "good.wav")
    _drop_rushes(qtbot, rushes_tab, good_path)
    damaged_path = tmp_path / "damaged.mp3"
    damaged_path.write_text("not audio")
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))

    with qtbot.waitSignal(rushes_tab.loading.load_failed, timeout=10000):
        rushes_tab.add_rush_files([damaged_path])

    assert len(warnings) == 1
    assert rushes_tab.get_rush_paths() == (str(good_path),)


def test_open_button_adds_every_chosen_file(qtbot, tmp_path, monkeypatch):
    rushes_tab = _build_tab(qtbot)
    chosen_paths = [str(_write_rush(tmp_path / "take.aiff")), str(_write_rush(tmp_path / "take.mp3"))]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (chosen_paths, ""))

    rushes_tab.open_button.click()
    qtbot.waitUntil(lambda: all(block.is_loaded() for block in rushes_tab.blocks), timeout=10000)

    assert _block_names(rushes_tab) == ["take.aiff", "take.mp3"]


def test_each_block_seeks_stops_and_zooms_on_its_own(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav"))
    first_block, second_block = rushes_tab.blocks

    first_block.waveform_view.seek_requested.emit(1.5)
    first_block.transport_bar.zoom_in_button.click()

    assert first_block.transport_bar.time_code_label.text() == "00:00:01.500"
    assert first_block.waveform_view.playhead.value() == 1.5
    assert second_block.transport_bar.time_code_label.text() == "00:00:00.000"
    first_start, first_end = first_block.waveform_view.get_visible_time_range()
    assert first_end - first_start < 1.2
    assert second_block.waveform_view.get_visible_time_range() == (0, 2.0)

    first_block.transport_bar.stop_button.click()
    assert first_block.transport_bar.time_code_label.text() == "00:00:00.000"
    first_block.transport_bar.fit_button.click()
    assert first_block.waveform_view.get_visible_time_range() == (0, 2.0)


def test_one_rush_sounds_at_a_time_and_space_goes_to_the_last_one_used(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav"))
    first_block, second_block = rushes_tab.blocks
    paused_blocks = []
    for block in (first_block, second_block):
        block.pause = lambda block=block: paused_blocks.append(block)
    toggled_blocks = []
    second_block.toggle_play_pause = lambda: toggled_blocks.append(second_block)

    second_block.playback_started.emit()
    assert paused_blocks == [first_block]

    second_block.transport_bar.stop_button.click()  # using a block makes it the active one
    rushes_tab.toggle_active_rush()
    assert toggled_blocks == [second_block]


def test_zoomed_view_follows_the_playhead_while_playing(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    waveform_view = rushes_tab.blocks[0].waveform_view
    waveform_view.view_box.setXRange(0, 0.5, padding=0)

    waveform_view.set_playhead(1.2, is_playing=True)

    visible_start, visible_end = waveform_view.get_visible_time_range()
    assert visible_start <= 1.2 <= visible_end


def test_saved_rushes_are_read_when_the_tab_is_shown_and_a_missing_one_can_be_removed(qtbot, tmp_path):
    saved_path = _write_rush(tmp_path / "saved.wav")
    missing_path = tmp_path / "gone.wav"
    rushes_tab = _build_tab(qtbot, (str(saved_path), str(missing_path)))
    assert rushes_tab.blocks == []  # nothing read before the tab is shown
    assert rushes_tab.get_rush_paths() == (str(saved_path), str(missing_path))

    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks[0].is_loaded(), timeout=10000)

    missing_block = rushes_tab.blocks[1]
    assert "Missing" in missing_block.status_label.text()
    assert str(missing_path) in missing_block.status_label.text()
    missing_block.remove_button.click()
    assert rushes_tab.get_rush_paths() == (str(saved_path),)


def _write_clipped_rush(audio_path, clipped_starts_seconds):
    samples = (0.5 * numpy.sin(numpy.linspace(0, 2000, SAMPLE_RATE * 2))).astype("float32")
    for clipped_start in clipped_starts_seconds:
        first_frame = int(clipped_start * SAMPLE_RATE)
        samples[first_frame : first_frame + 50] = 1.0
    soundfile.write(str(audio_path), samples, SAMPLE_RATE)
    return audio_path


def test_a_clipped_rush_shows_its_saturations_in_red(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)

    _drop_rushes(qtbot, rushes_tab, _write_clipped_rush(tmp_path / "loud.wav", [0.5, 1.25]))

    block = rushes_tab.blocks[0]
    assert block.saturation_button.text() == "2 saturations"
    assert not block.saturation_button.isHidden()
    assert "00:00:00.500" in block.saturation_button.toolTip()
    assert "00:00:01.250" in block.saturation_button.toolTip()
    saturated_values = block.waveform_view.get_saturated_curve_values()
    assert 0 < numpy.count_nonzero(saturated_values) <= 4  # only the peaks around the two clipped passages


def test_a_clean_rush_shows_no_saturation(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)

    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "clean.wav"))

    block = rushes_tab.blocks[0]
    assert block.saturation_button.isHidden()
    assert not block.waveform_view.get_saturated_curve_values().any()


def test_the_saturation_button_goes_to_the_next_saturation_and_keeps_the_zoom(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_clipped_rush(tmp_path / "loud.wav", [0.5, 1.25]))
    block = rushes_tab.blocks[0]
    waveform_view = block.waveform_view
    waveform_view.view_box.setXRange(0, 0.2, padding=0)  # zoomed in, away from both saturations

    block.saturation_button.click()

    assert block.transport_bar.time_code_label.text() == "00:00:00.500"
    assert waveform_view.playhead.value() == 0.5
    visible_start, visible_end = waveform_view.get_visible_time_range()
    assert visible_end - visible_start == pytest.approx(0.2)
    assert visible_start < 0.5 < visible_end

    block.saturation_button.click()
    assert block.transport_bar.time_code_label.text() == "00:00:01.250"
    block.saturation_button.click()
    assert block.transport_bar.time_code_label.text() == "00:00:00.500"  # after the last: the first again
