"""Overviews of an analyzed script: scenes, lists of elements per type, character statistics.

Everything is computed from `AnalyzedScript.classified_lines`; the UI shows these
lists and uses `line_index` to jump back to the line in the full script.
"""

from bisect import bisect_right
from dataclasses import dataclass

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import (
    is_cue_type,
    is_dialog_type,
    is_scene_heading_type,
    list_line_types,
    list_sound_design_types,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType


@dataclass(frozen=True)
class ScriptScene:
    """A scene heading and the lines it covers.

    Attributes:
        title: Heading text, e.g. "SEQUENCE 01".
        line_index: Index of the heading line.
        end_line_index: Index just after the last line of the scene.
    """

    title: str
    line_index: int
    end_line_index: int


@dataclass(frozen=True)
class ScriptOccurrence:
    """One classified segment, with its context, for list views.

    Attributes:
        line_index: Line of the segment in the script.
        scene_title: Title of the scene containing it ("" before the first scene).
        speaker_name: Character speaking on that line, if any (the names joined when there are several).
        element_type: Type of the segment.
        text: Text of the segment.
        is_doubtful: The classifier was not sure about the type.
        start, end: The segment's place in its line (a sound inside a dialog line is only a part of it).
        speaker_names: The characters speaking on that line: several only where the user said so (split, group line).
    """

    line_index: int
    scene_title: str
    speaker_name: str
    element_type: ScriptElementType
    text: str
    is_doubtful: bool
    start: int = 0
    end: int = 0
    speaker_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class CharacterStats:
    """How much a character speaks.

    Attributes:
        name: Display name of the character.
        spoken_line_count: Number of times the character speaks (number of cues).
        word_count: Number of words in the character's dialog.
        first_scene_title: Scene of the first cue ("" before the first scene).
    """

    name: str
    spoken_line_count: int
    word_count: int
    first_scene_title: str


def list_scenes(analyzed_script: AnalyzedScript) -> list[ScriptScene]:
    """Return the scenes in reading order; each one ends where the next one starts."""
    heading_line_indexes = [
        classified_line.line_index
        for classified_line in analyzed_script.classified_lines
        if classified_line.is_scene_heading_line
    ]
    line_count = len(analyzed_script.classified_lines)
    end_line_indexes = heading_line_indexes[1:] + [line_count]
    script_lines = analyzed_script.loaded_script.lines
    return [
        ScriptScene(script_lines[line_index].text.strip(), line_index, end_line_index)
        # No heading: no scene, though the script's end is in `end_line_indexes`.
        for line_index, end_line_index in zip(heading_line_indexes, end_line_indexes, strict=False)
    ]


def find_scene_at(scenes: list[ScriptScene], line_index: int) -> ScriptScene | None:
    """Return the scene containing `line_index`, or None before the first scene."""
    scene_start_indexes = [scene.line_index for scene in scenes]
    scene_position = bisect_right(scene_start_indexes, line_index) - 1
    return scenes[scene_position] if scene_position >= 0 else None


def list_occurrences(
    analyzed_script: AnalyzedScript,
    element_types: set[ScriptElementType] | None = None,
    speaker_name: str = "",
    only_doubtful: bool = False,
) -> list[ScriptOccurrence]:
    """Return the segments matching the filters, in reading order.

    Args:
        element_types: Keep only these types (None keeps all), with the types shown as them (notes bring front matter).
        speaker_name: Keep only lines spoken by this character, alone or with others ("" keeps all).
        only_doubtful: Keep only segments the classifier was not sure about.
    """
    if element_types is not None:
        element_types = set(list_line_types(lambda line_type: line_type.shown_as in element_types))
    scenes = list_scenes(analyzed_script)
    script_lines = analyzed_script.loaded_script.lines
    occurrences = []
    for classified_line in analyzed_script.classified_lines:
        if speaker_name and speaker_name not in classified_line.speaker_names:
            continue
        for segment in classified_line.segments:
            if element_types is not None and segment.element_type not in element_types:
                continue
            if only_doubtful and not segment.is_doubtful:
                continue
            occurrences.append(
                ScriptOccurrence(
                    line_index=classified_line.line_index,
                    scene_title=_get_scene_title(scenes, classified_line.line_index, segment.element_type),
                    speaker_name=", ".join(classified_line.speaker_names),
                    element_type=segment.element_type,
                    text=script_lines[classified_line.line_index].text[segment.start : segment.end].strip(),
                    is_doubtful=segment.is_doubtful,
                    start=segment.start,
                    end=segment.end,
                    speaker_names=classified_line.speaker_names,
                )
            )
    return occurrences


def list_sound_design_texts(analyzed_script: AnalyzedScript) -> list[str]:
    """The text of each sound-design direction, in reading order ("bruit : pas, échelle", "porte")."""
    return [occurrence.text for occurrence in list_occurrences(analyzed_script, set(list_sound_design_types()))]


def compute_character_stats(analyzed_script: AnalyzedScript) -> list[CharacterStats]:
    """Return, for each character, the number of cues and of dialog words, in name order.

    A line shared by several characters ("Joe + Lala", a "Tous" line) counts for each of them.
    """
    scenes = list_scenes(analyzed_script)
    spoken_line_counts: dict[str, int] = {}
    word_counts: dict[str, int] = {}
    first_scene_titles: dict[str, str] = {}
    script_lines = analyzed_script.loaded_script.lines
    for classified_line in analyzed_script.classified_lines:
        line_text = script_lines[classified_line.line_index].text
        for segment in classified_line.segments:
            if is_cue_type(segment.element_type):
                scene_title = _get_scene_title(scenes, classified_line.line_index, segment.element_type)
                for speaker_name in classified_line.speaker_names:
                    spoken_line_counts[speaker_name] = spoken_line_counts.get(speaker_name, 0) + 1
                    first_scene_titles.setdefault(speaker_name, scene_title)
            elif is_dialog_type(segment.element_type):
                segment_word_count = len(line_text[segment.start : segment.end].split())
                for speaker_name in classified_line.speaker_names:
                    word_counts[speaker_name] = word_counts.get(speaker_name, 0) + segment_word_count
    return [
        CharacterStats(
            name, spoken_line_counts.get(name, 0), word_counts.get(name, 0), first_scene_titles.get(name, "")
        )
        for name in analyzed_script.character_names
    ]


def _get_scene_title(scenes: list[ScriptScene], line_index: int, element_type: ScriptElementType) -> str:
    """Title of the scene containing the line; "" for a heading itself (it is the scene)."""
    if is_scene_heading_type(element_type):
        return ""
    scene = find_scene_at(scenes, line_index)
    return scene.title if scene else ""
