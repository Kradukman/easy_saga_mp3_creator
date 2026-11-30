"""Tests for scenes, occurrence lists and character statistics."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.script_overview import (
    compute_character_stats,
    find_scene_at,
    list_occurrences,
    list_scenes,
)

SAMPLE_SCRIPT_TEXT = """Casting : Tyfus = Siridius

SEQUENCE 01
(Panique dans la taverne)
Tyfus - (baille) Bien dormi.
Thuna - Ah ça oui, très bien.
Tyfus - On y va ?

SEQUENCE 02
[Bruitage de porte]
Thuna - Allez !
Tyfus - J'arrive. [Générique]
Thuna - (en fond) Vite.
[porte]
"""


def _analyze_sample(tmp_path: Path):
    script_path = tmp_path / "sample.txt"
    script_path.write_text(SAMPLE_SCRIPT_TEXT, encoding="utf-8")
    return analyze_script(script_path)


def test_scenes_cover_the_lines_until_the_next_scene(tmp_path: Path):
    scenes = list_scenes(_analyze_sample(tmp_path))

    assert [(scene.title, scene.line_index, scene.end_line_index) for scene in scenes] == [
        ("SEQUENCE 01", 2, 8),
        ("SEQUENCE 02", 8, 15),
    ]
    assert find_scene_at(scenes, 1) is None
    assert find_scene_at(scenes, 9).title == "SEQUENCE 02"


def test_occurrences_have_scene_and_speaker(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)

    sound_and_music = list_occurrences(analyzed_script, {Type.SOUND_DESIGN, Type.MUSIC})

    assert [(occurrence.element_type, occurrence.text, occurrence.scene_title) for occurrence in sound_and_music] == [
        (Type.SOUND_DESIGN, "[Bruitage de porte]", "SEQUENCE 02"),
        (Type.MUSIC, "[Générique]", "SEQUENCE 02"),
        (Type.SOUND_DESIGN, "[porte]", "SEQUENCE 02"),  # no keyword: the glossary hears a door (to check)
    ]
    assert sound_and_music[1].speaker_name == "Tyfus"
    music = sound_and_music[1]  # inside a dialog line: its range is only its part of the line (Change type there)
    line_text = analyzed_script.loaded_script.lines[music.line_index].text
    assert line_text[music.start : music.end].strip() == "[Générique]"


def test_occurrences_of_one_character(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)

    thuna_lines = list_occurrences(analyzed_script, {Type.DIALOG, Type.INDICATION}, speaker_name="Thuna")

    assert [occurrence.text for occurrence in thuna_lines] == ["Ah ça oui, très bien.", "Allez !", "(en fond)", "Vite."]


def test_doubtful_only_and_notes_include_front_matter(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)

    assert [occurrence.text for occurrence in list_occurrences(analyzed_script, only_doubtful=True)] == ["[porte]"]
    assert list_occurrences(analyzed_script, {Type.NOTE})[0].text == "Casting : Tyfus = Siridius"


def test_character_stats_count_cues_and_dialog_words(tmp_path: Path):
    stats_by_name = {stats.name: stats for stats in compute_character_stats(_analyze_sample(tmp_path))}

    assert stats_by_name["Tyfus"].spoken_line_count == 3
    assert stats_by_name["Tyfus"].word_count == len("Bien dormi. On y va ? J'arrive.".split())
    assert stats_by_name["Thuna"].first_scene_title == "SEQUENCE 01"
