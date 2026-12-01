"""The small player of one audio file: loads in the background, the latest file wins, plays on demand."""

import numpy
import pytest
import soundfile
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import QWidget

from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.ui.common.audio_player_block import AudioPlayerBlock
from waveform_gestures import _drag_up_on_waveform

needs_sound_output = pytest.mark.skipif(not QMediaDevices.audioOutputs(), reason="no sound output on this machine")


def _write_sound(tmp_path, name, seconds):
    audio_path = tmp_path / name
    soundfile.write(str(audio_path), numpy.zeros(int(48000 * seconds), dtype="float32"), 48000)
    return audio_path


def _build_player(qtbot):
    player = AudioPlayerBlock()
    qtbot.addWidget(player)
    player.show()
    return player


def test_an_empty_player_says_so(qtbot):
    player = _build_player(qtbot)
    assert player.file_name_label.text() == "No sound selected"
    assert not player.waveform_view.isVisible()


def test_files_dropped_on_any_part_go_to_what_holds_the_block(qtbot):
    player = _build_player(qtbot)
    assert [part for part in player.findChildren(QWidget) if part.acceptDrops()] == []


def test_a_loaded_sound_shows_its_name_and_duration(qtbot, tmp_path):
    player = _build_player(qtbot)
    player.load(_write_sound(tmp_path, "door.wav", 2.5))
    assert player.status_label.text() == "Loading…"
    qtbot.waitUntil(player.is_loaded)
    assert player.file_name_label.text() == "door.wav"
    assert player.status_label.text() == ""
    assert player.waveform_view.isVisible()
    assert "00:00:02.500" in player.transport_bar.duration_label.text()
    assert not player.playback.is_playing()


def test_the_latest_sound_asked_wins(qtbot, tmp_path):
    player = _build_player(qtbot)
    player.load(_write_sound(tmp_path, "first.wav", 1))
    player.load(_write_sound(tmp_path, "second.wav", 1))
    qtbot.waitUntil(player.is_loaded)
    qtbot.wait(50)  # the first read ends too: it must not replace the second
    assert player.get_audio_path().name == "second.wav"
    assert player.file_name_label.text() == "second.wav"


def test_a_file_that_cannot_be_read_says_so(qtbot, tmp_path):
    player = _build_player(qtbot)
    broken_path = tmp_path / "broken.wav"
    broken_path.write_bytes(b"not a sound")
    player.load(broken_path)
    qtbot.waitUntil(lambda: player.status_label.text() == "Cannot read this file.")
    assert not player.is_loaded()


@needs_sound_output
def test_play_once_loaded(qtbot, tmp_path):
    player = _build_player(qtbot)
    player.load(_write_sound(tmp_path, "rain.wav", 2), play=True)
    qtbot.waitUntil(player.playback.is_playing)
    player.toggle_play_pause()
    assert not player.playback.is_playing()
    player.clear()
    assert player.file_name_label.text() == "No sound selected"


def _write_tone(tmp_path, name, seconds):
    audio_path = tmp_path / name
    times = numpy.arange(int(48000 * seconds)) / 48000
    soundfile.write(str(audio_path), (0.1 * numpy.sin(2 * numpy.pi * 440 * times)).astype("float32"), 48000)
    return audio_path


def test_a_drag_up_changes_the_volume_and_a_reset_clears_it(qtbot, tmp_path):
    player = _build_player(qtbot)
    tone_path = _write_tone(tmp_path, "tone.wav", 2)
    player.load(tone_path)
    qtbot.waitUntil(player.is_loaded)
    loudest_before = player.waveform_view.get_drawn_maximums().max()
    changes = []
    player.gain_changed.connect(lambda path, gain: changes.append((path, gain)))

    player.waveform_view.gain_change_requested.emit(0.0, 2.0, 6.0, False)  # dragging: drawn, not yet kept
    assert player.waveform_view.get_drawn_maximums().max() > 1.9 * loudest_before
    assert changes == []
    player.waveform_view.gain_change_requested.emit(0.0, 2.0, 0.0, True)  # let go
    assert player.volume_note_label.text() == "Volume changed"
    [(changed_path, gain)] = changes
    assert changed_path == tone_path and gain.passages[0].gain_db == 6.0

    reset_selection_action, reset_whole_action = player.build_waveform_menu().actions()
    assert reset_whole_action.text() == "Reset volume of the whole sound"
    reset_whole_action.trigger()
    assert not changes[-1][1].is_changed()
    assert player.volume_note_label.text() == ""


def test_a_sound_loads_with_its_kept_volume_and_another_without(qtbot, tmp_path):
    player = _build_player(qtbot)
    player.load(_write_tone(tmp_path, "loud.wav", 1), gain=RushGain((GainPassage(0.0, 1.0, 6.0),)))
    qtbot.waitUntil(player.is_loaded)
    assert player.volume.rush_gain.is_changed()
    player.load(_write_tone(tmp_path, "plain.wav", 1))
    qtbot.waitUntil(player.is_loaded)
    assert not player.volume.rush_gain.is_changed()


def test_a_real_mouse_drag_up_changes_the_volume(qtbot, tmp_path):
    player = _build_player(qtbot)
    player.resize(700, 220)
    player.load(_write_tone(tmp_path, "tone.wav", 2))
    qtbot.waitUntil(player.is_loaded)
    changes = []
    player.gain_changed.connect(lambda path, gain: changes.append(gain))
    _drag_up_on_waveform(player.waveform_view, 1.0, 24)  # about +6 dB, on the whole sound (no selection)
    (passage,) = player.volume.rush_gain.passages
    assert (passage.start_seconds, passage.end_seconds) == (0.0, 2.0)
    assert passage.gain_db > 4.0
    assert changes and changes[-1] == player.volume.rush_gain
