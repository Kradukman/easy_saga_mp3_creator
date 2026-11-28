"""An episode's sound-design lines by scene, then by the ambiance in force."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.sound_design.sound_cues import list_scene_sounds
from sound_cues_fixtures import SCRIPT_TEXT


def _scene_sounds(tmp_path: Path):
    script_path = tmp_path / "episode.txt"
    script_path.write_text(SCRIPT_TEXT, encoding="utf-8")
    return list_scene_sounds(analyze_script(script_path))


def _outline(scene_sounds):
    return [
        (
            scene.scene_title,
            [(ambiance.place_text, [cue.text for cue in ambiance.sounds]) for ambiance in scene.ambiances],
        )
        for scene in scene_sounds
    ]


def test_sounds_by_scene_and_ambiance(tmp_path):
    assert _outline(_scene_sounds(tmp_path)) == [
        ("", [(None, ["[Bruitage de porte]"])]),
        (
            "SEQUENCE 01",
            [
                (None, ["[Bruitage de klaxon]"]),
                ("Ambiance taverne", ["(coup de marteau)", "[Bruitage de verre cassé]"]),
                ("Ambiance gare", []),
            ],
        ),
        ("SEQUENCE 02", [(None, ["[Bruitage de pas]"])]),
    ]


def test_each_sound_has_its_line_and_english_words(tmp_path):
    scene_sounds = _scene_sounds(tmp_path)
    hammer = scene_sounds[1].ambiances[1].sounds[0]
    assert hammer.line_index == 6
    assert hammer.english_words == ("hammer hit",)
    assert scene_sounds[1].count_sounds() == 3
    assert scene_sounds[1].ambiances[1].place_line_index == 4
