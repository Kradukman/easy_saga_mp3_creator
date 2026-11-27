"""The small player of one audio file: loads in the background, the latest file wins, plays on demand."""

import numpy
import pytest
import soundfile
from PySide6.QtMultimedia import QMediaDevices

from easy_saga.ui.common.audio_player_block import AudioPlayerBlock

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
