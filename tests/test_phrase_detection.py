"""Tests of the live phrases cut at the speaker's pauses, and of their pieces (a loud tone stands for speech)."""

import numpy

from easy_saga.ml.phrase_detection import HeardPiece, PhraseDetector, find_speech_with_silero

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


def _feed_pieces(detector: PhraseDetector, sound: numpy.ndarray) -> list[HeardPiece]:
    heard_pieces = []
    for chunk_start in range(0, len(sound), _CHUNK):
        heard_pieces.extend(detector.add_samples(sound[chunk_start : chunk_start + _CHUNK]))
    return heard_pieces


def _feed(detector: PhraseDetector, sound: numpy.ndarray) -> list[numpy.ndarray]:
    """The whole phrases heard."""
    return [heard_piece.phrase_samples for heard_piece in _feed_pieces(detector, sound) if heard_piece.is_phrase_end]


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


def test_a_short_phrase_is_one_piece_the_whole_phrase():
    detector = PhraseDetector(_find_loud_samples, longest_piece_seconds=2.0)
    heard_pieces = _feed_pieces(detector, numpy.concatenate([_build_sound(1.5, True), _build_sound(1, False)]))
    assert len(heard_pieces) == 1
    assert heard_pieces[0].is_whole_phrase
    assert len(heard_pieces[0].samples) == len(heard_pieces[0].phrase_samples)


def test_a_long_phrase_comes_in_pieces_then_whole_at_the_pause():
    detector = PhraseDetector(_find_loud_samples, longest_piece_seconds=2.0)
    heard_pieces = _feed_pieces(detector, numpy.concatenate([_build_sound(5.5, True), _build_sound(1, False)]))
    assert [heard_piece.piece_number for heard_piece in heard_pieces] == [0, 1, 2]
    assert [heard_piece.is_phrase_end for heard_piece in heard_pieces] == [False, False, True]
    piece_seconds = [len(heard_piece.samples) / _RATE for heard_piece in heard_pieces[:2]]
    assert all(1.5 <= seconds <= 2.3 for seconds in piece_seconds)
    joined_pieces = numpy.concatenate([heard_piece.samples for heard_piece in heard_pieces])
    assert numpy.array_equal(joined_pieces, heard_pieces[-1].phrase_samples)  # nothing lost, nothing twice


def test_a_piece_is_cut_at_the_quietest_moment_between_two_words():
    detector = PhraseDetector(_find_loud_samples, longest_piece_seconds=2.0)
    # A short gap between two words in the last half second before the piece is due (2 s): the cut is in the gap.
    sound = numpy.concatenate([_build_sound(1.6, True), _build_sound(0.15, False), _build_sound(2, True)])
    first_piece = _feed_pieces(detector, sound)[0]
    assert 1.6 * _RATE <= len(first_piece.samples) <= 1.75 * _RATE


def test_without_a_piece_length_only_whole_phrases_come():
    detector = PhraseDetector(_find_loud_samples)
    heard_pieces = _feed_pieces(detector, numpy.concatenate([_build_sound(6, True), _build_sound(1, False)]))
    assert len(heard_pieces) == 1 and heard_pieces[0].is_whole_phrase


def test_stopping_ends_the_phrase_being_said():
    detector = PhraseDetector(_find_loud_samples, longest_piece_seconds=2.0)
    heard_pieces = _feed_pieces(detector, _build_sound(3, True))
    last_piece = detector.finish()
    assert last_piece.is_phrase_end and last_piece.piece_number == len(heard_pieces)
    assert len(last_piece.phrase_samples) == 3 * _RATE
    assert detector.finish() is None  # nothing more is being said
