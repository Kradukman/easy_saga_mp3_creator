"""Choose the tags of a sound from what both models heard (no model here: their scores only).

- CED ("tagger") gives a probability per AudioSet label (0–1; several can be high).
- CLAP gives a cosine similarity per word of the vocabulary. Its values depend on the sound (the best word may be at
  0.5 for one sound, 0.7 for another), so they are made relative: the best word scores 1, a word `clap_spread` below
  it scores 0 (`get_clap_relative_scores`).

Three ways to combine them (a setting):
- union: a label CED finds (≥ `union_tagger_threshold`) or one CLAP finds (relative ≥ `clap_threshold`);
- weighted: `weight × CED + (1 − weight) × CLAP relative` ≥ `weighted_threshold` (a label one model did not keep
  counts 0 for it);
- cascade (default): CED proposes its labels (≥ `cascade_candidate_threshold`, its best `cascade_candidate_count`),
  kept when CLAP agrees (relative ≥ `cascade_clap_agreement`) or when CED is sure (≥ `cascade_tagger_sure`: CLAP
  often hears "Rapping" in plain speech); the user's own words (unknown to CED) are added when
  CLAP finds them (relative ≥ `clap_threshold`).
The tags are sorted best first (mean of both scores) and at most `max_tags` are kept.

The file name, when it means something (`file_name_words.py`: pas_neige → footsteps, snow), is a third opinion:
- its words are tags, first (the user named the sound), unless a chosen label already says them ("footsteps" is in
  "Walk, footsteps");
- the audio tags that agree with the name (CLAP text similarity ≥ `name_agreement`) come before the others; the
  others stay only when the models are fairly sure (CED ≥ `unsupported_tagger_sure`, or CED ≥
  `cascade_candidate_threshold` with CLAP relative ≥ `unsupported_clap_sure`): a quiet room tone named "couloir"
  loses "Ship". Only when the name relates to one of the labels the models heard: a name that says nothing about the
  sound ("ICON1", "house_mid2") leaves the audio tags as they are;
- a label close to the name (≥ `name_rescue_agreement`) is added when the sound supports it (CED ≥
  `name_rescue_tagger` or CLAP relative ≥ `name_rescue_clap`), even if the mode left it out (a room tone named
  "appartement_amb" gets "Inside, small room"; "verre_casser" gets "Smash, crash"). `max_tags` counts audio tags only.
`IGNORED_LABELS` are AudioSet labels that say nothing about a sound effect ("Sound effect").
The numbers are in `config/sound_library.toml` [fusion] (with how they were tuned), read when tags are chosen.
"""

from dataclasses import dataclass, field
from enum import Enum

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.text_folding import split_words


class FusionMode(Enum):
    """How the tags of the two models are put together: all of them, weighted, or the second checking the first."""

    UNION = "union"
    WEIGHTED = "weighted"
    CASCADE = "cascade"


# Between two tags when they are shown or written: AudioSet labels hold commas themselves ("Whoosh, swoosh, swish").
TAG_SEPARATOR = "; "
IGNORED_LABELS = frozenset({"Sound effect"})
DEFAULT_TAGGER_WEIGHT = 0.5
DEFAULT_MAX_TAGS = 8


@dataclass(frozen=True)
class FusionSettings:
    """The user's choices for the fusion of the two models' tags."""

    mode: FusionMode = FusionMode.CASCADE
    tagger_weight: float = DEFAULT_TAGGER_WEIGHT  # weighted mode: CED's share (0–1)
    max_tags: int = DEFAULT_MAX_TAGS
    own_words: tuple[str, ...] = ()  # the user's words, in CLAP's vocabulary besides the AudioSet labels


@dataclass(frozen=True)
class NameEvidence:
    """What the file name says: its English words, and how close each label is to them (CLAP, text to text)."""

    words: tuple[str, ...] = ()
    label_scores: dict[str, float] = field(default_factory=dict)


def choose_tags(
    tagger_scores: dict[str, float],
    clap_scores: dict[str, float],
    fusion_settings: FusionSettings,
    name_evidence: NameEvidence = NameEvidence(),
) -> list[str]:
    """The sound's tags, best first: the name's words, then the audio tags (those agreeing with the name first)."""
    clap_relative_scores = get_clap_relative_scores(clap_scores)
    if fusion_settings.mode == FusionMode.UNION:
        tag_scores = _choose_by_union(tagger_scores, clap_relative_scores)
    elif fusion_settings.mode == FusionMode.WEIGHTED:
        tag_scores = _choose_by_weight(tagger_scores, clap_relative_scores, fusion_settings.tagger_weight)
    else:
        tag_scores = _choose_by_cascade(tagger_scores, clap_relative_scores, fusion_settings.own_words)
    for label in IGNORED_LABELS:
        tag_scores.pop(label, None)
    agreeing_labels: set[str] = set()
    if name_evidence.words:
        agreeing_labels = _check_against_name(
            tag_scores, tagger_scores, clap_relative_scores, name_evidence, fusion_settings.own_words
        )
    audio_tags = sorted(tag_scores, key=lambda tag: (tag in agreeing_labels, tag_scores[tag]), reverse=True)
    audio_tags = audio_tags[: fusion_settings.max_tags]
    name_tags = [word for word in name_evidence.words if not _is_said_by(word, audio_tags)]
    return [*name_tags, *audio_tags]


def _check_against_name(
    tag_scores: dict[str, float],
    tagger_scores: dict[str, float],
    clap_relative_scores: dict[str, float],
    name_evidence: NameEvidence,
    own_words: tuple[str, ...],
) -> set[str]:
    """Add the labels the name and the sound both support, then, if one of the tags relates to the name, drop the
    tags it does not support unless the models are sure (the user's own words CLAP heard stay); `tag_scores` is
    changed. The labels agreeing with the name."""
    rules = get_configuration().sound_library.fusion
    name_scores = name_evidence.label_scores
    for label, name_score in name_scores.items():
        is_supported = (
            tagger_scores.get(label, 0.0) >= rules.name_rescue_tagger
            or clap_relative_scores.get(label, 0.0) >= rules.name_rescue_clap
        )
        if name_score >= rules.name_rescue_agreement and is_supported and label not in IGNORED_LABELS:
            tag_scores.setdefault(label, _mean_score(label, tagger_scores, clap_relative_scores))
    agreeing_labels = {tag for tag in tag_scores if name_scores.get(tag, 0.0) >= rules.name_agreement}
    if not agreeing_labels:
        return agreeing_labels  # the name says nothing about what the models heard: the audio tags stay
    for tag in [tag for tag in tag_scores if tag not in agreeing_labels and tag not in own_words]:
        tagger_score, clap_score = tagger_scores.get(tag, 0.0), clap_relative_scores.get(tag, 0.0)
        is_sure = tagger_score >= rules.unsupported_tagger_sure or (
            tagger_score >= rules.cascade_candidate_threshold and clap_score >= rules.unsupported_clap_sure
        )
        if not is_sure:
            del tag_scores[tag]
    return agreeing_labels


def _is_said_by(word: str, tags: list[str]) -> bool:
    """Whether one of the tags holds all the word's words ("footsteps" in "Walk, footsteps"; "birds" in "Bird")."""
    word_parts = _get_singular_parts(word)
    return any(word_parts <= _get_singular_parts(tag) for tag in tags)


def _get_singular_parts(text: str) -> set[str]:
    return {part.removesuffix("s") for part in split_words(text, r"[a-z]+")}


def get_clap_relative_scores(clap_scores: dict[str, float]) -> dict[str, float]:
    """CLAP's similarities on 0–1: the best word 1, a word `clap_spread` below it (or lower) 0."""
    rules = get_configuration().sound_library.fusion
    if not clap_scores:
        return {}
    best_similarity = max(clap_scores.values())
    return {
        word: min(1.0, max(0.0, 1.0 - (best_similarity - similarity) / rules.clap_spread))
        for word, similarity in clap_scores.items()
    }


def _mean_score(label: str, tagger_scores: dict[str, float], clap_relative_scores: dict[str, float]) -> float:
    return (tagger_scores.get(label, 0.0) + clap_relative_scores.get(label, 0.0)) / 2


def _choose_by_union(tagger_scores: dict[str, float], clap_relative_scores: dict[str, float]) -> dict[str, float]:
    rules = get_configuration().sound_library.fusion
    found_labels = {
        label for label, probability in tagger_scores.items() if probability >= rules.union_tagger_threshold
    }
    found_labels |= {word for word, score in clap_relative_scores.items() if score >= rules.clap_threshold}
    return {label: _mean_score(label, tagger_scores, clap_relative_scores) for label in found_labels}


def _choose_by_weight(
    tagger_scores: dict[str, float], clap_relative_scores: dict[str, float], tagger_weight: float
) -> dict[str, float]:
    rules = get_configuration().sound_library.fusion
    weighted_scores = {
        label: tagger_weight * tagger_scores.get(label, 0.0)
        + (1 - tagger_weight) * clap_relative_scores.get(label, 0.0)
        for label in tagger_scores.keys() | clap_relative_scores.keys()
    }
    return {label: score for label, score in weighted_scores.items() if score >= rules.weighted_threshold}


def _choose_by_cascade(
    tagger_scores: dict[str, float], clap_relative_scores: dict[str, float], own_words: tuple[str, ...]
) -> dict[str, float]:
    rules = get_configuration().sound_library.fusion
    proposed_labels = sorted(
        (label for label, probability in tagger_scores.items() if probability >= rules.cascade_candidate_threshold),
        key=tagger_scores.__getitem__,
        reverse=True,
    )[: rules.cascade_candidate_count]
    confirmed_labels = {
        label
        for label in proposed_labels
        if clap_relative_scores.get(label, 0.0) >= rules.cascade_clap_agreement
        or tagger_scores[label] >= rules.cascade_tagger_sure
    }
    found_own_words = {word for word in own_words if clap_relative_scores.get(word, 0.0) >= rules.clap_threshold}
    return {
        label: _mean_score(label, tagger_scores, clap_relative_scores) for label in confirmed_labels | found_own_words
    }
