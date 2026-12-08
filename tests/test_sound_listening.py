"""A sound of the script listened for in the finished episode: words in English, windows on one grid, heard once."""

from pathlib import Path

import numpy

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.sound_listening import ClapSoundScorer
from easy_saga.ml.clap_audio_features import CLAP_SAMPLE_RATE

_EXPLOSION = numpy.array([1.0, 0.0], dtype=numpy.float32)
_QUIET = numpy.array([0.0, 1.0], dtype=numpy.float32)


class _FakeClap:
    """An "explosion" from 10 s on; the audio's vector says whether its samples are loud."""

    def __init__(self) -> None:
        self.embedded_texts: list[str] = []
        self.heard_windows = 0

    def embed_audio(self, samples_48k: numpy.ndarray) -> numpy.ndarray:
        self.heard_windows += 1
        return _EXPLOSION if samples_48k.mean() > 0.5 else _QUIET

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded_texts += texts
        return [_EXPLOSION.tolist() if "explosion" in text else _QUIET.tolist() for text in texts]


def _read_fake_audio(_path: Path, start_seconds: float, end_seconds: float, sample_rate: int) -> numpy.ndarray:
    assert sample_rate == CLAP_SAMPLE_RATE
    loudness = 1.0 if start_seconds >= 10.0 else 0.0
    return numpy.full(round((end_seconds - start_seconds) * sample_rate), loudness, dtype=numpy.float32)


def _build_scorer(fake_clap: _FakeClap) -> ClapSoundScorer:
    rules = get_configuration().finish.placement
    return ClapSoundScorer(Path("episode.mp3"), fake_clap, fake_clap, {}, rules, _read_fake_audio)


def test_the_french_words_are_heard_in_english_where_the_sound_is():
    fake_clap = _FakeClap()

    scores = _build_scorer(fake_clap).score_windows(8.0, 13.0, "explosion sourde")

    assert fake_clap.embedded_texts and "explosion" in fake_clap.embedded_texts[0]
    best_start = max(scores, key=lambda score: score[1])[0]
    assert best_start >= 10.0
    assert scores[0] == (8.0, 0.0)


def test_a_window_is_heard_once_for_every_sound_looking_there():
    fake_clap = _FakeClap()
    scorer = _build_scorer(fake_clap)

    scorer.score_windows(8.0, 13.0, "explosion sourde")
    heard_once = fake_clap.heard_windows
    scorer.score_windows(9.0, 12.0, "porte qui claque")

    assert fake_clap.heard_windows == heard_once


def test_a_sound_without_known_words_is_not_listened_for():
    assert _build_scorer(_FakeClap()).score_windows(0.0, 5.0, "...") == []
