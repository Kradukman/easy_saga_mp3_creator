"""A rush read for playing with its volume changes: the samples gained and clipped, the file untouched."""

import os
from functools import partial

import numpy
import pytest
import soundfile

from easy_saga.audio.gained_audio_stream import GainedAudioReader
from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_factors, with_gain_added

SAMPLE_RATE = 8000


def _write_quarter_amplitude_wav(audio_path, seconds=2.0, channel_count=1):
    samples = numpy.full((int(SAMPLE_RATE * seconds), channel_count), 0.25, dtype="float32")
    soundfile.write(str(audio_path), samples, SAMPLE_RATE, subtype="FLOAT")
    return audio_path


def _read_all(reader):
    chunks = []
    while chunk := reader.read(1000):
        chunks.append(numpy.frombuffer(chunk, dtype=numpy.float32))
    return numpy.concatenate(chunks)


def test_the_second_half_made_louder_and_the_file_untouched(tmp_path):
    audio_path = _write_quarter_amplitude_wav(tmp_path / "take.wav")
    original_bytes = audio_path.read_bytes()
    original_modified_ns = os.stat(audio_path).st_mtime_ns
    rush_gain = with_gain_added(RushGain(), 1.0, 2.0, 6.0)

    samples = _read_all(GainedAudioReader(audio_path, partial(get_gain_factors, rush_gain)))

    assert samples[:SAMPLE_RATE] == pytest.approx(0.25)
    assert samples[SAMPLE_RATE:] == pytest.approx(0.5, abs=0.002)
    assert audio_path.read_bytes() == original_bytes
    assert os.stat(audio_path).st_mtime_ns == original_modified_ns


def test_past_full_scale_the_samples_are_clipped(tmp_path):
    audio_path = _write_quarter_amplitude_wav(tmp_path / "take.wav")
    rush_gain = with_gain_added(RushGain(), 0.0, 2.0, 24.0)  # x15.8: 0.25 -> 3.96
    samples = _read_all(GainedAudioReader(audio_path, partial(get_gain_factors, rush_gain)))
    assert samples.max() == 1.0


def test_seek_and_a_gain_changed_while_reading(tmp_path):
    audio_path = _write_quarter_amplitude_wav(tmp_path / "take.wav", channel_count=2)
    reader = GainedAudioReader(audio_path)
    assert (reader.channel_count, reader.bytes_per_frame) == (2, 8)

    reader.seek(1.5)
    assert reader.position_seconds == 1.5
    reader.set_gain(partial(get_gain_factors, with_gain_added(RushGain(), 0.0, 2.0, -6.0)))
    stereo_samples = numpy.frombuffer(reader.read(10), dtype=numpy.float32)

    assert len(stereo_samples) == 20
    assert stereo_samples == pytest.approx(0.125, abs=0.001)
    assert reader.read(SAMPLE_RATE * 10) and reader.read(10) == b""  # the end of the file


def test_a_device_rate_gets_the_same_sound_resampled_without_breaks_between_blocks(tmp_path):
    audio_path = tmp_path / "ramp.wav"
    ramp = numpy.linspace(-1.0, 1.0, SAMPLE_RATE, dtype="float32")  # one second
    soundfile.write(str(audio_path), ramp, SAMPLE_RATE, subtype="FLOAT")
    reader = GainedAudioReader(audio_path)
    reader.set_output_format(SAMPLE_RATE * 6, 1)
    assert reader.count_remaining_frames() == pytest.approx(SAMPLE_RATE * 6, abs=6)

    samples = _read_all(reader)

    assert len(samples) == pytest.approx(SAMPLE_RATE * 6, abs=6)
    assert numpy.diff(samples) == pytest.approx(2.0 / (SAMPLE_RATE * 6), rel=0.01)  # a straight ramp, block to block
    assert reader.count_remaining_frames() == 0


def test_a_seek_while_resampled_starts_at_its_time(tmp_path):
    audio_path = tmp_path / "ramp.wav"
    soundfile.write(str(audio_path), numpy.linspace(0.0, 1.0, SAMPLE_RATE, dtype="float32"), SAMPLE_RATE)
    reader = GainedAudioReader(audio_path)
    reader.set_output_format(SAMPLE_RATE // 2, 1)

    reader.seek(0.5)

    first_sample = numpy.frombuffer(reader.read(1), dtype=numpy.float32)[0]
    assert first_sample == pytest.approx(0.5, abs=0.001)
    assert reader.position_seconds == pytest.approx(0.5, abs=0.001)


def test_mono_is_doubled_for_a_stereo_device_and_stereo_averaged_for_a_mono_one(tmp_path):
    mono_reader = GainedAudioReader(_write_quarter_amplitude_wav(tmp_path / "mono.wav", seconds=0.1))
    mono_reader.set_output_format(SAMPLE_RATE, 2)
    assert len(_read_all(mono_reader)) == 2 * int(SAMPLE_RATE * 0.1)

    stereo_path = tmp_path / "stereo.wav"
    soundfile.write(
        str(stereo_path), numpy.tile([[0.2, 0.6]], (800, 1)).astype("float32"), SAMPLE_RATE, subtype="FLOAT"
    )
    stereo_reader = GainedAudioReader(stereo_path)
    stereo_reader.set_output_format(SAMPLE_RATE, 1)
    assert _read_all(stereo_reader) == pytest.approx(0.4)
