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

The file name, when it means something (`file_name_words.py`: pas_neige → footsteps, snow), is a third opinion:
- its words are tags, first (the user named the sound), unless a chosen label already says them ("footsteps" is in
  "Walk, footsteps");
- the audio tags that agree with the name (CLAP text similarity ≥ `NAME_AGREEMENT`) come before the others; the
  others stay only when the models are fairly sure (CED ≥ `UNSUPPORTED_TAGGER_SURE`, or CED ≥ `CASCADE_CANDIDATE_
  THRESHOLD` with CLAP relative ≥ `UNSUPPORTED_CLAP_SURE`): a quiet room tone named "couloir" loses "Ship". Only when
  the name relates to one of the labels the models heard: a name that says nothing about the sound ("ICON1",
  "house_mid2") leaves the audio tags as they are;
- a label close to the name (≥ `NAME_RESCUE_AGREEMENT`) is added when the sound supports it (CED ≥
  `NAME_RESCUE_TAGGER` or CLAP relative ≥ `NAME_RESCUE_CLAP`), even if the mode left it out (a room tone named
  "appartement_amb" gets "Inside, small room"; "verre_casser" gets "Smash, crash"). `max_tags` counts audio tags only.
`IGNORED_LABELS` are AudioSet labels that say nothing about a sound effect ("Sound effect").
The numbers were tuned on two folders: game sound effects (impacts, animals, crowds, voices) and French-named
recordings (footsteps in snow, doors, room tones): see the comments next to them.
"""

from dataclasses import dataclass, field
from enum import Enum

from easy_saga.core.common.text_folding import split_words


class FusionMode(Enum):
    """How the tags of the two models are put together: all of them, weighted, or the second checking the first."""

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
# CLAP's text similarity of a label to the name's words from which they agree: "footsteps" / "Walk, footsteps" 0.76,
# "door" / "Door" 0.90, "door creak" / "Door" 0.75; unrelated pairs stay under it ("coffee machine" / "Blender" 0.57).
# Single words of a name are vaguer than labels ("close" / "Ping" 0.80, "snow" / "Rustling leaves" 0.79): adding a
# label needs a closer name and real support from the sound.
NAME_AGREEMENT = 0.7
NAME_RESCUE_AGREEMENT = 0.75
NAME_RESCUE_TAGGER = 0.1
NAME_RESCUE_CLAP = 0.5
UNSUPPORTED_TAGGER_SURE = 0.25  # an audio tag the name does not support: CED from 25 %…
UNSUPPORTED_CLAP_SURE = 0.6  # …or CED proposes it and CLAP is close to its best word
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
    name_scores = name_evidence.label_scores
    for label, name_score in name_scores.items():
        is_supported = (
            tagger_scores.get(label, 0.0) >= NAME_RESCUE_TAGGER
            or clap_relative_scores.get(label, 0.0) >= NAME_RESCUE_CLAP
        )
        if name_score >= NAME_RESCUE_AGREEMENT and is_supported and label not in IGNORED_LABELS:
            tag_scores.setdefault(label, _mean_score(label, tagger_scores, clap_relative_scores))
    agreeing_labels = {tag for tag in tag_scores if name_scores.get(tag, 0.0) >= NAME_AGREEMENT}
    if not agreeing_labels:
        return agreeing_labels  # the name says nothing about what the models heard: the audio tags stay
    for tag in [tag for tag in tag_scores if tag not in agreeing_labels and tag not in own_words]:
        tagger_score, clap_score = tagger_scores.get(tag, 0.0), clap_relative_scores.get(tag, 0.0)
        is_sure = tagger_score >= UNSUPPORTED_TAGGER_SURE or (
            tagger_score >= CASCADE_CANDIDATE_THRESHOLD and clap_score >= UNSUPPORTED_CLAP_SURE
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
