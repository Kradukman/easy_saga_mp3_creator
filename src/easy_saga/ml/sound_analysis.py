"""Analyse one sound of the library with both models: CED's AudioSet labels and CLAP's closeness to every word of
the vocabulary (the AudioSet labels and the user's own words). Only the best scores of each model are kept.

The file is read twice (16 kHz for CED, 48 kHz for CLAP): sound effects are short, this costs less than resampling
by hand. The vocabulary's vectors come from a cached text embedder, so they are computed once per word.

When the file name means something ("footsteps", "snow", "footsteps snow"), CLAP also tells how close each kept label
is to it, text to text (the best over the name's texts): the tags can then be checked against the name.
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
    """A model giving the vector of a word or a sentence (to compare tags with words)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text."""


@dataclass(frozen=True)
class SoundModelScores:
    """What both models heard in a sound.

    Attributes:
        tagger_scores: CED's probability (0–1) of its best AudioSet labels, best first.
        clap_scores: CLAP's cosine similarity (about 0.2–0.8) of the best words of the vocabulary, best first.
        clap_vector: The sound's normalised CLAP vector (to compare it later with any text, e.g. a script direction).
        duration_seconds: Length of the sound.
        name_label_scores: For each kept label, its best CLAP text similarity to the name's texts ({} if none).
    """

    tagger_scores: dict[str, float]
    clap_scores: dict[str, float]
    clap_vector: list[float]
    duration_seconds: float
    name_label_scores: dict[str, float]


def analyze_sound(
    sound_path: Path,
    tagger: SoundTagger,
    clap_model: ClapModel,
    word_embedder: WordEmbedder,
    vocabulary: list[str],
    name_texts: list[str],
) -> SoundModelScores:
    """Both models' best scores for the sound (raises av.FFmpegError if the file cannot be read)."""
    tagger_samples = read_mono_audio(sound_path, TAGGER_SAMPLE_RATE)
    tagger_scores = _keep_best(tagger.score(tagger_samples))
    sound_vector = clap_model.embed_audio(read_mono_audio(sound_path, CLAP_SAMPLE_RATE))
    word_vectors = numpy.array(word_embedder.embed(vocabulary), dtype=numpy.float32)
    clap_scores = _keep_best(dict(zip(vocabulary, (word_vectors @ sound_vector).tolist(), strict=True)))
    return SoundModelScores(
        tagger_scores=tagger_scores,
        clap_scores=clap_scores,
        clap_vector=sound_vector.tolist(),
        duration_seconds=len(tagger_samples) / TAGGER_SAMPLE_RATE,
        name_label_scores=_score_labels_against_name([*tagger_scores, *clap_scores], name_texts, word_embedder),
    )


def _score_labels_against_name(
    labels: list[str], name_texts: list[str], word_embedder: WordEmbedder
) -> dict[str, float]:
    """Each label's best CLAP text similarity to the name's texts."""
    if not name_texts:
        return {}
    labels = list(dict.fromkeys(labels))
    label_vectors = numpy.array(word_embedder.embed(labels), dtype=numpy.float32)
    name_vectors = numpy.array(word_embedder.embed(name_texts), dtype=numpy.float32)
    best_similarities = (label_vectors @ name_vectors.T).max(axis=1)
    return dict(zip(labels, best_similarities.tolist(), strict=True))


def _keep_best(label_scores: dict[str, float]) -> dict[str, float]:
    best_labels = sorted(label_scores, key=label_scores.__getitem__, reverse=True)[:KEPT_SCORE_COUNT]
    return {label: label_scores[label] for label in best_labels}
