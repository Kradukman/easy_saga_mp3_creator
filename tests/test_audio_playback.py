"""Playing a rush through the app's own audio stream: seek, play, the end of the file, the gain."""

from functools import partial

import numpy
import pytest
import soundfile
from PySide6.QtMultimedia import QAudioFormat, QMediaDevices

from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_factors, with_gain_added
from easy_saga.ui.common.audio_playback import AudioPlayback

needs_sound_output = pytest.mark.skipif(not QMediaDevices.audioOutputs(), reason="no sound output on this machine")


def _write_rush(tmp_path, seconds):
    audio_path = tmp_path / "take.wav"
    soundfile.write(str(audio_path), numpy.zeros(int(48000 * seconds), dtype="float32"), 48000)
    return audio_path


def test_a_seek_before_playing_is_where_the_playback_starts(qtbot, tmp_path):
    playback = AudioPlayback()
    reported_positions = []
    playback.position_changed.connect(reported_positions.append)

    playback.load(_write_rush(tmp_path, 5))
    playback.seek(3.25)

    assert playback.get_position_seconds() == 3.25
    assert reported_positions[-1] == 3.25
    playback.stop()
    assert playback.get_position_seconds() == 0.0


def test_the_gain_reaches_the_reader(qtbot, tmp_path):
    playback = AudioPlayback()
    playback.load(_write_rush(tmp_path, 1))
    louder = partial(get_gain_factors, with_gain_added(RushGain(), 0.0, 1.0, 6.0))

    playback.set_gain(louder)

    assert playback._reader._gain_factors is louder
    playback.load(_write_rush(tmp_path, 1))  # a new file keeps the gain given
    assert playback._reader._gain_factors is louder


@needs_sound_output
def test_it_plays_moves_on_and_stops_at_the_end_of_the_file(qtbot, tmp_path):
    playback = AudioPlayback()
    playback.load(_write_rush(tmp_path, 0.4))
    playing_states = []
    playback.playing_changed.connect(playing_states.append)

    playback.toggle_play_pause()

    assert playback.is_playing()
    qtbot.waitUntil(lambda: not playback.is_playing(), timeout=5000)
    assert playing_states == [True, False]
    assert playback.get_position_seconds() > 0.2


class _DeviceOfItsOwnFormat:
    """A sound device that takes only 44.1 kHz stereo (as some Windows and Linux devices)."""

    def isNull(self):
        return False

    def isFormatSupported(self, audio_format):
        return audio_format.sampleRate() == 44100 and audio_format.channelCount() == 2

    def preferredFormat(self):
        preferred_format = QAudioFormat()
        preferred_format.setSampleRate(44100)
        preferred_format.setChannelCount(2)
        return preferred_format


def test_a_device_that_refuses_the_files_format_gets_its_own_and_the_reader_converts(qtbot, tmp_path):
    playback = AudioPlayback()
    playback.load(_write_rush(tmp_path, 1))  # 48 kHz mono

    audio_format = playback._build_format(_DeviceOfItsOwnFormat())

    assert (audio_format.sampleRate(), audio_format.channelCount()) == (44100, 2)
    assert (playback._reader.output_sample_rate, playback._reader.channel_count) == (44100, 2)
