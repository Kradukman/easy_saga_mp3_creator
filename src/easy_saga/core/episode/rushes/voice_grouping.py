"""Group the clips of a rush by voice, from their voice signatures (one normalised vector per clip).

    1. Only the clips long enough to give a reliable signature form the groups: average-linkage clustering, the two
       closest groups (mean cosine similarity between their clips) merged until the closest are too far apart.
    2. Groups of a few clips (a cough, a noise) are dropped; every clip, short ones included, then joins the group
       whose centre is the nearest.
    3. A voice with too small a share of the clips joins the nearest bigger voice: a voice the user must decide on
       has to be worth it.
    4. The voices are numbered from 1, the most clips first.

The thresholds were tuned on a real rush (an actor, and the director reading the other parts as cues).
"""

from collections.abc import Sequence

import numpy
from easy_saga.core.common.vectors import normalize

SIGNATURE_SHORTEST_SECONDS = 0.8  # shorter clips give unreliable signatures: they never form a group
SAME_VOICE_LARGEST_DISTANCE = 0.6  # cosine distance (1 - similarity) between two groups still merged
SMALLEST_GROUP_CLIPS = 3  # fewer clips: not a voice (a cough, a noise)
SMALLEST_VOICE_SHARE = 0.10  # of the rush's clips: a smaller voice joins the nearest one


def group_voices(signatures: numpy.ndarray, durations: Sequence[float]) -> tuple[int, ...]:
    """The voice of each clip (1, 2…, by number of clips); all 1 when the voices cannot be told apart."""
    clip_count = len(durations)
    if clip_count == 0:
        return ()
    long_rows = [row for row, duration in enumerate(durations) if duration >= SIGNATURE_SHORTEST_SECONDS]
    groups = [group for group in _cluster(signatures, long_rows) if len(group) >= SMALLEST_GROUP_CLIPS]
    if len(groups) < 2:
        return (1,) * clip_count
    labels = _assign_to_nearest(signatures, [_get_centre(signatures, group) for group in groups])
    labels = _merge_small_voices(signatures, labels)
    return _number_by_size(labels)


def _cluster(signatures: numpy.ndarray, rows: list[int]) -> list[list[int]]:
    """Average-linkage clustering of `rows`: the group similarities are updated as groups merge (Lance-Williams)."""
    groups = [[row] for row in rows]
    if len(groups) < 2:
        return groups
    similarities = signatures[rows] @ signatures[rows].T
    numpy.fill_diagonal(similarities, -numpy.inf)
    sizes = numpy.ones(len(groups))
    is_alive = numpy.ones(len(groups), dtype=bool)
    while is_alive.sum() > 1:
        first, second = numpy.unravel_index(numpy.argmax(similarities), similarities.shape)
        if 1.0 - similarities[first, second] > SAME_VOICE_LARGEST_DISTANCE:
            break
        merged = (sizes[first] * similarities[first] + sizes[second] * similarities[second]) / (
            sizes[first] + sizes[second]
        )
        similarities[first], similarities[:, first] = merged, merged
        similarities[first, first] = -numpy.inf
        similarities[second], similarities[:, second] = -numpy.inf, -numpy.inf
        sizes[first] += sizes[second]
        is_alive[second] = False
        groups[first] += groups[second]
    return [group for group, alive in zip(groups, is_alive) if alive]


def _get_centre(signatures: numpy.ndarray, rows: Sequence[int]) -> numpy.ndarray:
    centre = signatures[list(rows)].mean(axis=0)
    return normalize(centre)


def _assign_to_nearest(signatures: numpy.ndarray, centres: list[numpy.ndarray]) -> numpy.ndarray:
    return (signatures @ numpy.array(centres).T).argmax(axis=1)


def _merge_small_voices(signatures: numpy.ndarray, labels: numpy.ndarray) -> numpy.ndarray:
    """The smallest voice under its share joins the voice whose centre is the nearest, until none is left."""
    smallest_clip_count = SMALLEST_VOICE_SHARE * len(labels)
    while True:
        voice_sizes = {label: int(numpy.sum(labels == label)) for label in set(labels.tolist())}
        small_voices = [label for label, size in voice_sizes.items() if size < smallest_clip_count]
        big_voices = [label for label, size in voice_sizes.items() if size >= smallest_clip_count]
        if not small_voices or not big_voices:
            return labels
        small_voice = min(small_voices, key=voice_sizes.get)
        small_centre = _get_centre(signatures, numpy.flatnonzero(labels == small_voice))
        nearest_voice = max(
            big_voices,
            key=lambda label: float(_get_centre(signatures, numpy.flatnonzero(labels == label)) @ small_centre),
        )
        labels = numpy.where(labels == small_voice, nearest_voice, labels)


def _number_by_size(labels: numpy.ndarray) -> tuple[int, ...]:
    by_size = sorted(set(labels.tolist()), key=lambda label: (-int(numpy.sum(labels == label)), label))
    voice_numbers = {label: number for number, label in enumerate(by_size, start=1)}
    return tuple(voice_numbers[label] for label in labels.tolist())
