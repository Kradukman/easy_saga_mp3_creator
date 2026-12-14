"""The header of an audio file: sample rate, length, channels."""

import numpy
import pytest
import soundfile

from easy_saga.audio.audio_file_info import read_audio_file_info


@pytest.mark.parametrize("audio_format", ["WAV", "AIFF", "FLAC", "OGG", "MP3"])
def test_reads_rate_length_and_channels_of_every_format(tmp_path, audio_format):
    audio_path = tmp_path / f"take.{audio_format.lower()}"
    stereo_samples = numpy.zeros((44100, 2), dtype="float32")
    soundfile.write(str(audio_path), stereo_samples, 44100, format=audio_format)

    audio_info = read_audio_file_info(audio_path)

    assert audio_info.sample_rate == 44100
    assert audio_info.channel_count == 2
    # MP3 and OGG encoders may add a few padding frames.
    assert audio_info.duration_seconds == pytest.approx(1.0, abs=0.1)


def test_a_file_that_is_not_audio_raises(tmp_path):
    fake_path = tmp_path / "fake.wav"
    fake_path.write_text("not audio", encoding="utf-8")
    with pytest.raises(soundfile.LibsndfileError):
        read_audio_file_info(fake_path)
