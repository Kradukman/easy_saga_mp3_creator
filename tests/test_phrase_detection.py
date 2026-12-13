"""Tests of the live phrases cut at the speaker's pauses (a loud tone stands for speech)."""

import numpy

from easy_saga.ml.phrase_detection import PhraseDetector, find_speech_with_silero

_RATE = 16000
_CHUNK = _RATE // 10  # the microphone gives a tenth of a second at a time


def _find_loud_samples(speech_samples: numpy.ndarray) -> list[tuple[int, int]]:
    """Speech = the samples louder than 0.1, as one range from the first to the last."""
    loud_indexes = numpy.flatnonzero(numpy.abs(speech_samples) > 0.1)
    if not len(loud_indexes):
        return []
    return [(int(loud_indexes[0]), int(loud_indexes[-1]) + 1)]


def _build_sound(seconds: float, is_speech: bool) -> numpy.ndarray:
    sample_count = int(seconds * _RATE)
    if not is_speech:
        return numpy.zeros(sample_count, dtype=numpy.float32)
    return (0.5 * numpy.sin(numpy.arange(sample_count) * 0.2)).astype(numpy.float32)


def _feed(detector: PhraseDetector, sound: numpy.ndarray) -> list[numpy.ndarray]:
    phrases = []
    for chunk_start in range(0, len(sound), _CHUNK):
        phrases.extend(detector.add_samples(sound[chunk_start : chunk_start + _CHUNK]))
    return phrases


def test_each_phrase_comes_after_its_pause():
    detector = PhraseDetector(_find_loud_samples)
    sound = numpy.concatenate(
        [_build_sound(1, False), _build_sound(1, True), _build_sound(1.5, False), _build_sound(2, True)]
    )
    phrases = _feed(detector, sound)
    assert len(phrases) == 1  # the second phrase has no pause after it yet
    assert 1.0 <= len(phrases[0]) / _RATE <= 1.5  # the speech and a little around it
    assert detector.is_in_phrase()
    assert len(_feed(detector, _build_sound(1, False))) == 1


def test_a_short_breath_does_not_end_the_phrase():
    detector = PhraseDetector(_find_loud_samples)
    sound = numpy.concatenate(
        [_build_sound(1, True), _build_sound(0.4, False), _build_sound(1, True), _build_sound(1.2, False)]
    )
    phrases = _feed(detector, sound)
    assert len(phrases) == 1
    assert len(phrases[0]) / _RATE >= 2.4


def test_silence_alone_gives_nothing_and_is_not_kept():
    detector = PhraseDetector(_find_loud_samples)
    assert _feed(detector, _build_sound(60, False)) == []
    assert len(detector._samples) <= 2 * _RATE


def test_a_very_long_phrase_is_cut_under_whisper_window():
    detector = PhraseDetector(_find_loud_samples)
    phrases = _feed(detector, _build_sound(27, True))
    assert len(phrases) == 1
    assert len(phrases[0]) / _RATE <= 25.5


def test_silero_hears_no_speech_in_silence():
    assert find_speech_with_silero(numpy.zeros(_RATE, dtype=numpy.float32)) == []
