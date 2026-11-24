"""Choose the tags of a sound from what both models heard (no model here: their scores only).

- CED ("tagger") gives a probability per AudioSet label (0–1; several can be high).
- CLAP gives a cosine similarity per word of the vocabulary. Its values depend on the sound (the best word may be at
  0.5 for one sound, 0.7 for another), so they are made relative: the best word scores 1, a word `CLAP_SPREAD` below
  it scores 0 (`get_clap_relative_scores`).

Three ways to combine them (a setting):
- union: a label CED finds (≥ `UNION_TAGGER_THRESHOLD`) or one CLAP finds (relative ≥ `CLAP_THRESHOLD`);
- weighted: `weight × CED + (1 − weight) × CLAP relative` ≥ `WEIGHTED_THRESHOLD` (a label one model did not keep
  counts 0 for it);
- cascade (default): CED proposes its labels (≥ `CASCADE_CANDIDATE_THRESHOLD`, its best `CASCADE_CANDIDATE_COUNT`),
  kept when CLAP agrees (relative ≥ `CASCADE_CLAP_AGREEMENT`) or when CED is sure (≥ `CASCADE_TAGGER_SURE`: CLAP
  often hears "Rapping" in plain speech); the user's own words (unknown to CED) are added when
  CLAP finds them (relative ≥ `CLAP_THRESHOLD`).
The tags are sorted best first (mean of both scores) and at most `max_tags` are kept.
The numbers were tuned on a folder of game sound effects (impacts, animals, water, crowds, buildings).
"""

from dataclasses import dataclass
from enum import Enum


class FusionMode(Enum):
    UNION = "union"
    WEIGHTED = "weighted"
    CASCADE = "cascade"


CLAP_SPREAD = 0.15  # cosine similarity below CLAP's best word at which a word scores 0
CLAP_THRESHOLD = 0.6  # relative CLAP score from which CLAP alone tags a sound
UNION_TAGGER_THRESHOLD = 0.15  # CED probability from which CED alone tags a sound (union)
WEIGHTED_THRESHOLD = 0.3  # weighted score from which a label is a tag
CASCADE_CANDIDATE_THRESHOLD = 0.02  # CED probability from which a label is proposed to CLAP
CASCADE_CANDIDATE_COUNT = 10
CASCADE_CLAP_AGREEMENT = 0.3  # relative CLAP score from which CLAP confirms a proposed label
CASCADE_TAGGER_SURE = 0.5  # CED probability from which a proposed label is kept without CLAP
# Between two tags when they are shown or written: AudioSet labels hold commas themselves ("Whoosh, swoosh, swish").
TAG_SEPARATOR = "; "
DEFAULT_TAGGER_WEIGHT = 0.5
DEFAULT_MAX_TAGS = 8


@dataclass(frozen=True)
class FusionSettings:
    mode: FusionMode = FusionMode.CASCADE
    tagger_weight: float = DEFAULT_TAGGER_WEIGHT  # weighted mode: CED's share (0–1)
    max_tags: int = DEFAULT_MAX_TAGS
    own_words: tuple[str, ...] = ()  # the user's words, in CLAP's vocabulary besides the AudioSet labels


def choose_tags(
    tagger_scores: dict[str, float], clap_scores: dict[str, float], fusion_settings: FusionSettings
) -> list[str]:
    """The sound's tags, best first."""
    clap_relative_scores = get_clap_relative_scores(clap_scores)
    if fusion_settings.mode == FusionMode.UNION:
        tag_scores = _choose_by_union(tagger_scores, clap_relative_scores)
    elif fusion_settings.mode == FusionMode.WEIGHTED:
        tag_scores = _choose_by_weight(tagger_scores, clap_relative_scores, fusion_settings.tagger_weight)
    else:
        tag_scores = _choose_by_cascade(tagger_scores, clap_relative_scores, fusion_settings.own_words)
    return sorted(tag_scores, key=tag_scores.__getitem__, reverse=True)[: fusion_settings.max_tags]


def get_clap_relative_scores(clap_scores: dict[str, float]) -> dict[str, float]:
    """CLAP's similarities on 0–1: the best word 1, a word `CLAP_SPREAD` below it (or lower) 0."""
    if not clap_scores:
        return {}
    best_similarity = max(clap_scores.values())
    return {
        word: min(1.0, max(0.0, 1.0 - (best_similarity - similarity) / CLAP_SPREAD))
        for word, similarity in clap_scores.items()
    }


def _mean_score(label: str, tagger_scores: dict[str, float], clap_relative_scores: dict[str, float]) -> float:
    return (tagger_scores.get(label, 0.0) + clap_relative_scores.get(label, 0.0)) / 2


def _choose_by_union(tagger_scores: dict[str, float], clap_relative_scores: dict[str, float]) -> dict[str, float]:
    found_labels = {label for label, probability in tagger_scores.items() if probability >= UNION_TAGGER_THRESHOLD}
    found_labels |= {word for word, score in clap_relative_scores.items() if score >= CLAP_THRESHOLD}
    return {label: _mean_score(label, tagger_scores, clap_relative_scores) for label in found_labels}


def _choose_by_weight(
    tagger_scores: dict[str, float], clap_relative_scores: dict[str, float], tagger_weight: float
) -> dict[str, float]:
    weighted_scores = {
        label: tagger_weight * tagger_scores.get(label, 0.0)
        + (1 - tagger_weight) * clap_relative_scores.get(label, 0.0)
        for label in tagger_scores.keys() | clap_relative_scores.keys()
    }
    return {label: score for label, score in weighted_scores.items() if score >= WEIGHTED_THRESHOLD}


def _choose_by_cascade(
    tagger_scores: dict[str, float], clap_relative_scores: dict[str, float], own_words: tuple[str, ...]
) -> dict[str, float]:
    proposed_labels = sorted(
        (label for label, probability in tagger_scores.items() if probability >= CASCADE_CANDIDATE_THRESHOLD),
        key=tagger_scores.__getitem__,
        reverse=True,
    )[:CASCADE_CANDIDATE_COUNT]
    confirmed_labels = {
        label
        for label in proposed_labels
        if clap_relative_scores.get(label, 0.0) >= CASCADE_CLAP_AGREEMENT or tagger_scores[label] >= CASCADE_TAGGER_SURE
    }
    found_own_words = {word for word in own_words if clap_relative_scores.get(word, 0.0) >= CLAP_THRESHOLD}
    return {
        label: _mean_score(label, tagger_scores, clap_relative_scores) for label in confirmed_labels | found_own_words
    }
