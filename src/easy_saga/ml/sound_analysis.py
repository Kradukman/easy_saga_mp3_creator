"""Analyse one sound of the library with both models: CED's AudioSet labels and CLAP's closeness to every word of
the vocabulary (the AudioSet labels and the user's own words). Only the best scores of each model are kept.

The file is read twice (16 kHz for CED, 48 kHz for CLAP): sound effects are short, this costs less than resampling
by hand. The vocabulary's vectors come from a cached text embedder, so they are computed once per word.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy

from easy_saga.audio.speech_audio import read_mono_audio
from easy_saga.ml.clap_audio_features import CLAP_SAMPLE_RATE
from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.sound_tagger import TAGGER_SAMPLE_RATE, SoundTagger

KEPT_SCORE_COUNT = 30  # best labels kept per model: enough for any tag choice, small to save


class WordEmbedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class SoundModelScores:
    """What both models heard in a sound.

    Attributes:
        tagger_scores: CED's probability (0–1) of its best AudioSet labels, best first.
        clap_scores: CLAP's cosine similarity (about 0.2–0.8) of the best words of the vocabulary, best first.
        clap_vector: The sound's normalised CLAP vector (to compare it later with any text, e.g. a script direction).
        duration_seconds: Length of the sound.
    """

    tagger_scores: dict[str, float]
    clap_scores: dict[str, float]
    clap_vector: list[float]
    duration_seconds: float


def analyze_sound(
    sound_path: Path, tagger: SoundTagger, clap_model: ClapModel, word_embedder: WordEmbedder, vocabulary: list[str]
) -> SoundModelScores:
    """Both models' best scores for the sound (raises av.FFmpegError if the file cannot be read)."""
    tagger_samples = read_mono_audio(sound_path, TAGGER_SAMPLE_RATE)
    tagger_scores = tagger.score(tagger_samples)
    sound_vector = clap_model.embed_audio(read_mono_audio(sound_path, CLAP_SAMPLE_RATE))
    word_vectors = numpy.array(word_embedder.embed(vocabulary), dtype=numpy.float32)
    similarities = word_vectors @ sound_vector
    return SoundModelScores(
        tagger_scores=_keep_best(tagger_scores),
        clap_scores=_keep_best(dict(zip(vocabulary, similarities.tolist()))),
        clap_vector=sound_vector.tolist(),
        duration_seconds=len(tagger_samples) / TAGGER_SAMPLE_RATE,
    )


def _keep_best(label_scores: dict[str, float]) -> dict[str, float]:
    best_labels = sorted(label_scores, key=label_scores.__getitem__, reverse=True)[:KEPT_SCORE_COUNT]
    return {label: label_scores[label] for label in best_labels}
