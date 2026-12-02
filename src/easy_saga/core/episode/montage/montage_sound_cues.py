"""The sound cues of an episode as the montage places them: each sound-design line of the script with its sounds to use.

The cues are the ones the Sound design tab shows (`sound_cues.list_scene_sounds`), in reading order; their sounds are
the recommendations the user kept "To use", in the order they are listed. A cue whose recommendations are not found
(never searched, or its line changed) has no sound.
"""

from dataclasses import dataclass

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.sound_design.sound_cues import list_scene_sounds, list_sound_cues
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations, find_cue_recommendations


@dataclass(frozen=True)
class MontageSoundCue:
    """A sound-design line of the script and the audio files to place for it.

    Attributes:
        line_index: Its script line: where it falls among the dialogs.
        text: What the script says ("Bruit : porte qui grince"), the name of its clips.
        sound_paths: Its sounds to use, in the order listed in the Sound design tab.
    """

    line_index: int
    text: str
    sound_paths: tuple[str, ...]


def list_montage_sound_cues(
    analyzed_script: AnalyzedScript, all_recommendations: tuple[CueRecommendations, ...]
) -> tuple[MontageSoundCue, ...]:
    """Every sound cue of the script, in reading order, with its sounds to use (none when it has no recommendations)."""
    montage_cues = []
    for sound_cue in list_sound_cues(list_scene_sounds(analyzed_script)):
        recommendations = find_cue_recommendations(all_recommendations, sound_cue.line_index, sound_cue.text)
        sound_paths = tuple(sound.path for sound in recommendations.sounds if sound.to_use) if recommendations else ()
        montage_cues.append(MontageSoundCue(sound_cue.line_index, sound_cue.text, sound_paths))
    return tuple(montage_cues)
