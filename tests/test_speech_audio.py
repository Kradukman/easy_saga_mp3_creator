"""Rush audio read for speech to text: 16 kHz mono float32, whatever the format (the real PyAV decoding)."""

import av
import numpy
import pytest
import soundfile

from easy_saga.audio.speech_audio import (
    SPEECH_SAMPLE_RATE,
    SpeechResampler,
    read_mono_audio_range,
    read_speech_audio,
)


@pytest.mark.parametrize("audio_format", ["WAV", "AIFF", "FLAC", "OGG", "MP3"])
def test_every_rush_format_becomes_16_khz_mono_float(tmp_path, audio_format):
    audio_path = tmp_path / f"take.{audio_format.lower()}"
    stereo_samples = numpy.stack([numpy.sin(numpy.linspace(0, 3000, 96000))] * 2, axis=1).astype("float32") * 0.5
    soundfile.write(str(audio_path), stereo_samples, 48000, format=audio_format)  # 2 seconds

    speech_samples = read_speech_audio(audio_path)

    assert speech_samples.dtype == numpy.float32
    assert speech_samples.ndim == 1
    assert abs(len(speech_samples) - 2 * SPEECH_SAMPLE_RATE) < 0.05 * SPEECH_SAMPLE_RATE  # encoder padding
    assert 0.3 < numpy.abs(speech_samples).max() <= 1.0


def test_a_file_that_is_not_audio_raises(tmp_path):
    fake_path = tmp_path / "fake.wav"
    fake_path.write_text("not audio", encoding="utf-8")
    with pytest.raises(av.FFmpegError):
        read_speech_audio(fake_path)


@pytest.mark.parametrize("audio_format", ["WAV", "MP3"])
def test_a_range_is_read_alone_at_its_place(tmp_path, audio_format):
    audio_path = tmp_path / f"episode.{audio_format.lower()}"
    silence = numpy.zeros(48000 * 6, dtype="float32")
    tone = (numpy.sin(numpy.linspace(0, 20000, 48000 * 6)) * 0.5).astype("float32")
    soundfile.write(str(audio_path), numpy.concatenate([silence, tone]), 48000, format=audio_format)  # tone from 6 s

    samples = read_mono_audio_range(audio_path, 5.0, 7.0, SPEECH_SAMPLE_RATE)

    assert len(samples) == 2 * SPEECH_SAMPLE_RATE
    loud_from = numpy.argmax(numpy.abs(samples) > 0.1) / SPEECH_SAMPLE_RATE
    assert abs(loud_from - 1.0) < 0.06  # the tone starts 1 s in (an MP3 encoder's delay is a few ms)


def test_live_stereo_48_khz_pieces_become_16_khz_mono():
    resampler = SpeechResampler(48000, 2)
    one_tenth = numpy.full(4800 * 2, 0.5, dtype=numpy.float32)  # a tenth of a second, both channels interleaved
    resampled_pieces = [resampler.resample(one_tenth) for _piece in range(10)]
    resampled_samples = numpy.concatenate(resampled_pieces)
    assert resampled_samples.dtype == numpy.float32
    assert abs(len(resampled_samples) - SPEECH_SAMPLE_RATE) < 100  # the filter keeps a few for the next piece
    # A steady level, mixed to mono as the files are (PyAV's downmix): no click where the pieces join.
    assert numpy.ptp(resampled_samples[1000:]) < 0.01
    assert resampled_samples[-1] > 0.4


def test_an_empty_piece_gives_no_samples():
    assert len(SpeechResampler(16000, 1).resample(numpy.zeros(0, dtype=numpy.float32))) == 0
