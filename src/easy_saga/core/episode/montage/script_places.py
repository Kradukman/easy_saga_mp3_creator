"""The places of an episode's script: its "Place and ambience" lines, grouped by the place they name.

A place line ("Chambre", "[Ambiance taverne]") says where the scene is from it on (`sound_cues.py` gives its sounds the
same rule). The same place written twice is one place: its key is its words, folded (case, accents and brackets left
out), so its plugins (Edit and Mix ▸ Places) are found again in every episode that names it. A Reaper track or
container is linked to a place by its name (`match_place`): the place's key, or the place's name as whole words in it.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import list_place_types
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern
from easy_saga.core.episode.script.script_overview import list_occurrences, list_scenes

_FRAMING = " []()"  # around a place's name in a script: "[Ambiance taverne]"


@dataclass(frozen=True)
class ScriptPlace:
    """A place of the script: its key, its name as first written, and the lines that name it, in reading order."""

    key: str
    name: str
    line_indexes: tuple[int, ...]


@dataclass(frozen=True)
class PlaceLines:
    """Where the script says each place starts (line → place key) and where its scenes start: a place lasts until
    the next place line or the next scene."""

    place_keys_by_line: dict[int, str]
    scene_line_indexes: tuple[int, ...] = ()


def list_place_lines(analyzed_script: AnalyzedScript) -> PlaceLines:
    """The place lines and scene lines of the script."""
    place_keys_by_line = {
        line_index: place.key for place in list_places(analyzed_script) for line_index in place.line_indexes
    }
    scene_line_indexes = tuple(scene.line_index for scene in list_scenes(analyzed_script))
    return PlaceLines(place_keys_by_line, scene_line_indexes)


def read_place_name(line_text: str) -> str:
    """The name a place line gives, without its framing ("[Ambiance taverne]" → "Ambiance taverne")."""
    return line_text.strip(_FRAMING)


def build_place_key(place_name: str) -> str:
    """The key of a place's name: its folded words ("[Pont d'atterrissage]" → "pont d atterrissage")."""
    return " ".join(split_words(place_name))


def list_places(analyzed_script: AnalyzedScript) -> list[ScriptPlace]:
    """The script's places, in order of first appearance."""
    names_by_key: dict[str, str] = {}
    lines_by_key: dict[str, list[int]] = {}
    for occurrence in list_occurrences(analyzed_script, set(list_place_types())):
        place_key = build_place_key(occurrence.text)
        if not place_key:
            continue
        names_by_key.setdefault(place_key, read_place_name(occurrence.text))
        lines_by_key.setdefault(place_key, []).append(occurrence.line_index)
    return [ScriptPlace(key, names_by_key[key], tuple(lines)) for key, lines in lines_by_key.items()]


def match_place(name: str, places: Sequence[ScriptPlace]) -> ScriptPlace | None:
    """The place a Reaper track or container is named after: the same words, else the place's name inside it."""
    name_key = build_place_key(name)
    same_place = next((place for place in places if place.key == name_key), None)
    if same_place is not None or not name_key:
        return same_place
    return next((place for place in places if build_whole_word_pattern([place.name]).search(name)), None)
