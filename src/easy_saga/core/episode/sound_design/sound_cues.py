"""The sound-design lines of an episode, grouped by scene, then by the ambiance they happen in.

The ambiance of a sound is the last "Place and ambience" line before it in its scene; a scene starts with none
("No ambiance"). A place with no sound after it is kept (the user sees the ambiance is there). The sounds before the
first scene heading form a scene with an empty title. Each sound comes with its English words (the sound library's
glossary), what the library is searched with.
"""

from dataclasses import dataclass, field

from easy_saga.core.application.sound_library.file_name_words import get_text_words
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import LineSounds, list_place_types, list_types_with
from easy_saga.core.episode.script.script_overview import find_scene_at, list_occurrences, list_scenes


@dataclass(frozen=True)
class SoundCue:
    """A sound-design line: where it is, what it says, and its English words ("[porte]" → door)."""

    line_index: int
    text: str
    english_words: tuple[str, ...]


@dataclass
class AmbianceSounds:
    """An ambiance of a scene (None: before any place line of the scene) and the sounds heard in it."""

    place_text: str | None
    place_line_index: int | None
    sounds: list[SoundCue] = field(default_factory=list)


@dataclass
class SceneSounds:
    """A scene ("" before the first heading) and its ambiances, in reading order."""

    scene_title: str
    scene_line_index: int | None
    ambiances: list[AmbianceSounds] = field(default_factory=list)

    def count_sounds(self) -> int:
        """The number of sounds of the scene's ambiances."""
        return sum(len(ambiance.sounds) for ambiance in self.ambiances)


def list_scene_sounds(analyzed_script: AnalyzedScript) -> list[SceneSounds]:
    """The scenes holding sounds or ambiances, each with its ambiances and their sounds, in reading order."""
    scenes = list_scenes(analyzed_script)
    place_types = set(list_place_types())
    occurrences = list_occurrences(analyzed_script, {*list_types_with(LineSounds.LIBRARY), *place_types})
    scene_sounds: list[SceneSounds] = []
    for occurrence in occurrences:
        scene = find_scene_at(scenes, occurrence.line_index)
        scene_line_index = scene.line_index if scene is not None else None
        if not scene_sounds or scene_sounds[-1].scene_line_index != scene_line_index:
            scene_sounds.append(SceneSounds(scene.title if scene is not None else "", scene_line_index))
        current_scene = scene_sounds[-1]
        if occurrence.element_type in place_types:
            current_scene.ambiances.append(AmbianceSounds(occurrence.text, occurrence.line_index))
            continue
        if not current_scene.ambiances:
            current_scene.ambiances.append(AmbianceSounds(None, None))
        sound_cue = SoundCue(occurrence.line_index, occurrence.text, get_text_words(occurrence.text, {}))
        current_scene.ambiances[-1].sounds.append(sound_cue)
    return scene_sounds


def list_sound_cues(scene_sounds: list[SceneSounds]) -> tuple[SoundCue, ...]:
    """The sounds of these scenes, in reading order."""
    return tuple(sound for scene in scene_sounds for ambiance in scene.ambiances for sound in ambiance.sounds)
