"""The sound cues the montage places: every sound-design line of the script, with its sounds to use."""

from pathlib import Path

from easy_saga.core.episode.montage.montage_sound_cues import list_montage_sound_cues
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations, RecommendedSound
from sound_cues_fixtures import SCRIPT_TEXT


def _analyzed_script(tmp_path: Path):
    script_path = tmp_path / "episode.txt"
    script_path.write_text(SCRIPT_TEXT, encoding="utf-8")
    return analyze_script(script_path)


def test_every_cue_in_reading_order_with_only_its_sounds_to_use(tmp_path):
    analyzed_script = _analyzed_script(tmp_path)
    door_line = list_montage_sound_cues(analyzed_script, ())[0].line_index
    door_sounds = (
        RecommendedSound("/sounds/door1.wav", 0.9),
        RecommendedSound("/sounds/door2.wav", 0.8, to_use=False),
        RecommendedSound("/sounds/mine.wav", None),
    )
    recommendations = (CueRecommendations(door_line, "[Bruitage de porte]", door_sounds),)

    cues = list_montage_sound_cues(analyzed_script, recommendations)

    assert [cue.text for cue in cues] == [
        "[Bruitage de porte]",
        "[Bruitage de klaxon]",
        "(coup de marteau)",
        "[Bruitage de verre cassé]",
        "[Bruitage de pas]",
    ]
    assert cues[0].sound_paths == ("/sounds/door1.wav", "/sounds/mine.wav")
    assert all(cue.sound_paths == () for cue in cues[1:])  # never searched: no sound
