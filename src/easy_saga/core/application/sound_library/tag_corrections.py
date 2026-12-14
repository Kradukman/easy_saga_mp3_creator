"""The user's corrections of a sound's tags, and how they teach the library: close sounds get them too.

A correction is the tags the user added and removed on a sound (right-click ▸ Edit tags…). It always applies to its
own sound. It also applies to the sounds that sound alike (CLAP vectors, cosine similarity): a removed tag from
`similar_for_removal`, an added tag only from `similar_for_addition`, closer, because different room tones are close
to each other (0.80–0.86 on the user's recordings) and "corridor" must not tag every room. Footsteps in snow are
0.85–0.89 from each other, two door creaks 0.84, unrelated sounds about 0.25. At most `largest_example_count` close
corrected sounds count, the closest applied last (it wins over farther ones); the sound's own correction applies
after them all, so it always wins.
Tags are compared ignoring case. The values are in `config/sound_library.toml` [corrections].
"""

from dataclasses import dataclass
from pathlib import Path

import numpy

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.vectors import normalize, normalize_rows


@dataclass(frozen=True)
class TagCorrection:
    """What the user changed in a sound's tags: the tags added and those removed."""

    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()

    def is_empty(self) -> bool:
        """True when the user changed nothing."""
        return not self.added and not self.removed


class CorrectionExamples:
    """The corrected sounds of the library with their CLAP vectors, to find the ones close to a sound at once."""

    def __init__(self, corrected_sounds: list[tuple[Path, tuple[float, ...], TagCorrection]]) -> None:
        self._paths = [path for path, _vector, _correction in corrected_sounds]
        self._corrections = [correction for _path, _vector, correction in corrected_sounds]
        vectors = numpy.array([vector for _path, vector, _correction in corrected_sounds], dtype=numpy.float32)
        if len(vectors):
            vectors = normalize_rows(vectors)
        self._vectors = vectors

    def find_close(self, sound_path: Path, sound_vector: tuple[float, ...]) -> list[tuple[float, TagCorrection]]:
        """(similarity, correction) of the other corrected sounds close enough to remove a tag, closest first."""
        rules = get_configuration().sound_library.corrections
        if not len(self._vectors) or not sound_vector:
            return []
        vector = numpy.asarray(sound_vector, dtype=numpy.float32)
        similarities = self._vectors @ normalize(vector)
        close_examples = [
            (float(similarity), self._corrections[index])
            for index, similarity in enumerate(similarities)
            if similarity >= rules.similar_for_removal and self._paths[index] != sound_path
        ]
        return sorted(close_examples, key=lambda example: example[0], reverse=True)[: rules.largest_example_count]


def apply_corrections(
    tags: list[str], own_correction: TagCorrection | None, close_examples: list[tuple[float, TagCorrection]]
) -> list[str]:
    """The tags with the close sounds' corrections (`close_examples`: closest first), then the sound's own."""
    rules = get_configuration().sound_library.corrections
    corrected_tags = list(tags)
    for similarity, correction in reversed(close_examples):
        corrected_tags = _apply(corrected_tags, correction, may_add=similarity >= rules.similar_for_addition)
    if own_correction is not None:
        corrected_tags = _apply(corrected_tags, own_correction, may_add=True)
    return corrected_tags


def _apply(tags: list[str], correction: TagCorrection, may_add: bool) -> list[str]:
    removed_keys = {tag.casefold() for tag in correction.removed}
    kept_tags = [tag for tag in tags if tag.casefold() not in removed_keys]
    if may_add:
        kept_keys = {tag.casefold() for tag in kept_tags}
        kept_tags += [tag for tag in correction.added if tag.casefold() not in kept_keys]
    return kept_tags
