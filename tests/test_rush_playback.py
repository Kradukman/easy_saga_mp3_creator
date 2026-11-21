"""Playing a rush: a position asked while Qt still loads the file is kept, never lost to a 0."""

import numpy
import soundfile

from easy_saga.ui.episode.rushes.rush_playback import RushPlayback


def test_a_seek_right_after_loading_lands_where_asked(qtbot, tmp_path):
    audio_path = tmp_path / "take.wav"
    soundfile.write(str(audio_path), numpy.zeros(48000 * 5, dtype="float32"), 48000)
    playback = RushPlayback()
    reported_positions = []
    playback.position_changed.connect(reported_positions.append)

    playback.load(audio_path)
    assert not playback._is_media_loaded()  # Qt loads the file in the background
    playback.seek(3.25)

    assert playback.get_position_seconds() == 3.25
    qtbot.waitUntil(lambda: playback._is_media_loaded(), timeout=5000)
    qtbot.waitUntil(lambda: playback._media_player.position() == 3250, timeout=5000)
    assert reported_positions[-1] == 3.25  # never pulled back to 0 meanwhile
    assert playback.get_position_seconds() == 3.25
