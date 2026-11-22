"""Checks on the real example scripts in example/scripts/ (local only, not in git).

These tests are skipped when the folder is missing (e.g. on another computer or in CI), and each one when a file it
reads is missing.
"""

from pathlib import Path

import pytest

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.character_suggestions import (
    NameSimilarityVerdict,
    find_group_lines,
    find_shared_line_candidates,
    find_similar_name_pairs,
)
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_overview import compute_character_stats, list_scenes

EXAMPLE_SCRIPTS_FOLDER = Path(__file__).parent.parent / "example" / "scripts"

pytestmark = pytest.mark.skipif(not EXAMPLE_SCRIPTS_FOLDER.is_dir(), reason="example scripts not available")


def _analyze_example(file_name: str):
    """The analysis of an example script; the test is skipped when that file is not there."""
    script_path = EXAMPLE_SCRIPTS_FOLDER / file_name
    if not script_path.exists():
        pytest.skip(f"example script missing: {file_name}")
    return analyze_script(script_path)


# File name -> (expected cue style, characters that must be found, names that must not be characters).
EXPECTED_ANALYSIS_BY_FILE_NAME = {
    "013 - Episode 13.docx": (
        CharacterCueStyle.NAME_LINE_WITH_COLON,
        {"Tyfus", "Thuna", "Escro’aka"},
        {"Siridius", "WolF"},
    ),
    "CLO_contagion.docx": (CharacterCueStyle.CENTERED_NAME_LINE, {"Zarbi", "Jerefa", "Olrich"}, set()),
    "Code Lyok Ouille _ Paris, Tu Dois Rêver.docx": (
        CharacterCueStyle.CENTERED_NAME_LINE,
        {"Jerefa", "Olrich", "Xananas"},
        {"GeeF"},
    ),
    "Faites entrer l'accusé.docx": (
        CharacterCueStyle.INLINE,
        {"Juge", "Lebrun", "Trubli", "Feuille"},
        {"Maître LeBrun"},
    ),
    "La loge 4.docx": (CharacterCueStyle.CENTERED_NAME_LINE, {"Bohort", "Kradukman", "Cladall"}, {"La loge 4"}),
    "RPG - Episode 1.docx": (CharacterCueStyle.INLINE, {"Guillaume", "Quentin", "Thomas"}, set()),
    "Tasheman s2e0.docx": (CharacterCueStyle.CENTERED_NAME_LINE, {"Mike Powel", "Chimère 1", "Obiwan"}, {"Mike powel"}),
    "edit_ep6_embarquement.txt": (CharacterCueStyle.INLINE, {"NELI", "KERGAN", "MERE", "OUVRIER 1"}, set()),
    "scenariste.rtfd": (CharacterCueStyle.UPPERCASE_NAME_LINE, {"ERNEST", "JOHN"}, set()),
}


@pytest.mark.parametrize("file_name", sorted(EXPECTED_ANALYSIS_BY_FILE_NAME))
def test_example_script_conventions_and_characters(file_name: str):
    expected_cue_style, expected_characters, forbidden_characters = EXPECTED_ANALYSIS_BY_FILE_NAME[file_name]

    analyzed_script = _analyze_example(file_name)

    assert analyzed_script.format_profile.cue_style == expected_cue_style
    character_names = set(analyzed_script.character_names)
    assert expected_characters <= character_names
    assert not forbidden_characters & character_names


def test_same_script_gives_same_characters_in_docx_odt_and_pdf():
    character_names_by_format = {
        extension: _analyze_example(f"013 - Episode 13.{extension}").character_names
        for extension in ("docx", "odt", "pdf")
    }
    assert character_names_by_format["docx"] == character_names_by_format["odt"] == character_names_by_format["pdf"]


def test_episode_13_scenes_and_most_talkative_character():
    for extension in ("docx", "odt", "pdf"):
        analyzed_script = _analyze_example(f"013 - Episode 13.{extension}")
        scene_titles = [scene.title for scene in list_scenes(analyzed_script)]
        assert [title for title in scene_titles if title.startswith("SEQUENCE")] == [
            f"SEQUENCE 0{number}" for number in range(1, 7)
        ]
        most_talkative = max(compute_character_stats(analyzed_script), key=lambda stats: stats.spoken_line_count)
        assert most_talkative.name == "Thuna"


def test_character_review_suggestions_on_real_scripts():
    decisions = CharacterDecisions()
    expected_verdicts_by_script = {
        "Code Lyok Ouille _ Paris, Tu Dois Rêver.docx": {
            ("Coquelicod", "Coqulicod"): NameSimilarityVerdict.TYPO,
            ("Coquelicot", "Coquelicod"): NameSimilarityVerdict.TWO_CHARACTERS,
        },
        "CLO_contagion.docx": {
            ("Assistant", "Assistant du directeur"): NameSimilarityVerdict.TYPO,
            ("Coquelicod", "Coquelicot"): NameSimilarityVerdict.TWO_CHARACTERS,
        },
        "RPG - Episode 1.docx": {("Maman Thomas", "Mamant Thomas"): NameSimilarityVerdict.TYPO},
    }
    for file_name, expected_verdicts in expected_verdicts_by_script.items():
        analyzed_script = _analyze_example(file_name)
        similar_pairs = find_similar_name_pairs(analyzed_script, compute_character_stats(analyzed_script), decisions)
        assert {(pair.first_name, pair.second_name): pair.verdict for pair in similar_pairs} == expected_verdicts

    loge_script = _analyze_example("La loge 4.docx")
    shared_candidates = find_shared_line_candidates(loge_script.character_names, decisions)
    assert [(candidate.name, candidate.suggested_parts) for candidate in shared_candidates] == [
        ("Kradukman + Zylann", ("Kradukman", "Zylann"))
    ]

    for file_name, group_name in (("Faites entrer l'accusé.docx", "Tous"), ("CLO_contagion.docx", "Tout le monde")):
        group_lines = find_group_lines(_analyze_example(file_name), decisions)
        assert group_lines and all(group_line.speaker_name == group_name for group_line in group_lines)


def _find_classified_line(analyzed_script, text_start: str):
    """The classified line whose text starts with `text_start`, and its text."""
    script_lines = analyzed_script.loaded_script.lines
    line_index = next(index for index, line in enumerate(script_lines) if line.text.startswith(text_start))
    return analyzed_script.classified_lines[line_index], script_lines[line_index].text


def _segment_types(classified_line) -> list[str]:
    return [segment.element_type.name for segment in classified_line.segments]


def test_tasheman_08_pdf_reads_paragraphs_not_printed_lines():
    analyzed_script = _analyze_example("Tasheman08.pdf")

    wrapped_speech, wrapped_speech_text = _find_classified_line(analyzed_script, "Obiwan : Je conçois")
    assert wrapped_speech_text.endswith("un repas de MA composition.")
    assert _segment_types(wrapped_speech) == ["CHARACTER", "DIALOG"]
    first_speech, _text = _find_classified_line(analyzed_script, "MPVO : J’ai tout dit")
    assert first_speech.speaker_names == ("MPVO",)
    door_cue, _text = _find_classified_line(analyzed_script, "Luc (EQ : porte)")
    assert door_cue.speaker_names == ("Luc",)


def test_tasheman_08_pdf_has_only_bracketed_whole_line_directions():
    analyzed_script = _analyze_example("Tasheman08.pdf")
    script_lines = analyzed_script.loaded_script.lines

    unspoken_texts = [
        script_lines[classified_line.line_index].text.strip()
        for classified_line in analyzed_script.classified_lines[1:]
        if classified_line.segments and not classified_line.speaker_names
    ]
    assert all(text.startswith(("[", "(", "…")) for text in unspoken_texts)


def test_episode_13_pdf_reads_the_same_lines_as_the_docx():
    line_texts_by_format = {
        extension: [
            " ".join(script_line.text.split())
            for script_line in _analyze_example(f"013 - Episode 13.{extension}").loaded_script.lines
            if not script_line.is_blank
        ]
        for extension in ("docx", "pdf")
    }
    assert line_texts_by_format["pdf"] == line_texts_by_format["docx"]


def test_speech_over_several_paragraphs_and_direction_over_several_paragraphs():
    trial_script = _analyze_example("Faites entrer l'accusé.docx")
    continuation, _text = _find_classified_line(trial_script, "Ceci est inadmissible")
    assert continuation.speaker_names == ("Trubli",)
    assert _segment_types(continuation) == ["DIALOG"]

    rpg_script = _analyze_example("RPG - Episode 1.docx")
    title_band, _text = _find_classified_line(rpg_script, "Bandeau titre")
    assert _segment_types(title_band) == ["INDICATION"]
    assert "Bandeau titre" not in rpg_script.character_names
