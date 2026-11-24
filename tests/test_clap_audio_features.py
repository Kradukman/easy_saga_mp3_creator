"""CLAP's input: a 10 s log-mel spectrogram (1001 frames × 64 Slaney mel bands) of 48 kHz samples."""

import numpy

from easy_saga.ml.clap_audio_features import CLAP_SAMPLE_RATE, WINDOW_SAMPLES, build_clap_inputs


def _sine(frequency, seconds):
    times = numpy.arange(int(seconds * CLAP_SAMPLE_RATE)) / CLAP_SAMPLE_RATE
    return (0.5 * numpy.sin(2 * numpy.pi * frequency * times)).astype(numpy.float32)


def test_a_short_sound_gives_one_window():
    clap_inputs = build_clap_inputs(_sine(440, 1.5))
    assert clap_inputs.shape == (1, 1, 1001, 64)
    assert clap_inputs.dtype == numpy.float32


def test_a_long_sound_gives_up_to_three_windows():
    assert build_clap_inputs(_sine(440, 35)).shape[0] == 3
    assert build_clap_inputs(_sine(440, 12)).shape[0] == 2


def test_a_low_tone_is_in_a_lower_band_than_a_high_tone():
    low_band = build_clap_inputs(_sine(200, 2))[0, 0, 500].argmax()
    high_band = build_clap_inputs(_sine(5000, 2))[0, 0, 500].argmax()
    assert low_band < high_band


def test_a_short_sound_is_repeated_then_silent():
    clap_inputs = build_clap_inputs(_sine(1000, 4))  # repeated twice: 8 s of tone, then 2 s of silence
    assert clap_inputs[0, 0, 400].max() > clap_inputs[0, 0, 950].max() + 50


def test_silence_and_an_empty_sound_are_floored():
    assert build_clap_inputs(numpy.zeros(0, dtype=numpy.float32)).min() == -100.0
    assert build_clap_inputs(numpy.zeros(WINDOW_SAMPLES, dtype=numpy.float32)).max() == -100.0
