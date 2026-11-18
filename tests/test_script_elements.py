"""Tests for the editor's element model, and Fountain writing and reading."""

from pathlib import Path

from easy_saga.core.episode.script.editing.fountain_writer import save_fountain_file, write_fountain_text
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.editing.script_elements import (
    InlineSegment,
    ScriptElement,
    analyze_script_elements,
    build_script_elements,
)
from easy_saga.core.episode.script.script_line import TextRun
from easy_saga.core.episode.script.script_overview import compute_character_stats

INLINE_SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "(Explosions en fond)",
        "NELI -- Par ici ! (hurlant) Vite !",
        "MERE, essoufflee -- Oh non.",
        "KERGAN -- Allez.",
        "NELI -- On y va.",
        "MERE -- Attends.",
        "KERGAN -- Go.",
        "NELI -- Encore.",
        "MERE -- Oui.",
        "KERGAN -- Partons.",
    ]
)
EDITED_ELEMENTS = [
    ScriptElement(Type.SCENE, "Scène 1 - Le hangar"),
    ScriptElement(Type.SOUND_DESIGN, "Explosions en fond"),
    ScriptElement(Type.CHARACTER, "Neli"),
    ScriptElement(Type.INDICATION, "essoufflée", is_in_speech=True),
    ScriptElement(Type.DIALOG, "Par ici ! (hurlant) Vite !", inline_segments=(InlineSegment(10, 19, Type.INDICATION),)),
    ScriptElement(Type.SOUND_DESIGN, "une porte claque", is_in_speech=True),
    ScriptElement(Type.DIALOG, "On y va."),
    ScriptElement(Type.INDICATION, "Ils courent vers la navette"),
    ScriptElement(Type.MUSIC, "Thème de l'évasion"),
    ScriptElement(Type.CHARACTER, "Kergan"),
    ScriptElement(Type.DIALOG, "Attends-moi !"),
    ScriptElement(Type.NOTE, "à réécrire"),
]


def _write_script(tmp_path: Path, file_name: str, text: str) -> Path:
    script_path = tmp_path / file_name
    script_path.write_text(text, encoding="utf-8")
    return script_path


def test_imported_cue_lines_become_character_direction_and_dialog(tmp_path):
    analyzed_script = analyze_script(_write_script(tmp_path, "hangar.txt", INLINE_SCRIPT_TEXT))
    script_elements = build_script_elements(analyzed_script)
    assert script_elements[:6] == [
        ScriptElement(Type.SCENE, "SEQUENCE 01"),
        ScriptElement(Type.INDICATION, "Explosions en fond"),  # no keyword: the rules say indication
        ScriptElement(Type.CHARACTER, "NELI"),
        ScriptElement(
            Type.DIALOG, "Par ici ! (hurlant) Vite !", inline_segments=(InlineSegment(10, 19, Type.INDICATION),)
        ),
        ScriptElement(Type.CHARACTER, "MERE"),
        ScriptElement(Type.INDICATION, "essoufflee", is_in_speech=True),
    ]


def test_elements_are_analyzed_without_guessing(tmp_path):
    analyzed_script = analyze_script_elements(EDITED_ELEMENTS, tmp_path / "new.fountain")
    assert analyzed_script.character_names == ("Kergan", "Neli")
    lines_by_name = {stats.name: stats.spoken_line_count for stats in compute_character_stats(analyzed_script)}
    assert lines_by_name == {"Neli": 1, "Kergan": 1}  # one speech each
    # The direction between speeches belongs to nobody.
    assert analyzed_script.classified_lines[7].speaker_name == ""
    assert analyzed_script.classified_lines[5].speaker_name == "Neli"


def test_fountain_round_trip_keeps_every_type(tmp_path):
    fountain_path = tmp_path / "hangar.fountain"
    save_fountain_file(fountain_path, EDITED_ELEMENTS)
    reopened_elements = build_script_elements(analyze_script(fountain_path))
    assert reopened_elements == EDITED_ELEMENTS


def test_fountain_text_is_readable(tmp_path):
    fountain_text = write_fountain_text(EDITED_ELEMENTS[:7])
    assert fountain_text == (
        ".Scène 1 - Le hangar\n"
        "\n"
        "!SFX: Explosions en fond\n"
        "\n"
        "@Neli\n"
        "(essoufflée)\n"
        "Par ici ! (hurlant) Vite !\n"
        "(SFX: une porte claque)\n"
        "On y va.\n"
    )


def test_fountain_files_from_other_tools_are_typed(tmp_path):
    fountain_text = "\n".join(
        [
            "Title: Le hangar",
            "Author: Quelqu'un",
            "",
            "INT. HANGAR - NUIT",
            "",
            "Les alarmes hurlent dans tout le hangar.",
            "",
            "NELI",
            "(essoufflée)",
            "Par ici !",
            "",
            "SFX: Une porte claque",
            "",
            "[[à revoir]]",
        ]
    )
    analyzed_script = analyze_script(_write_script(tmp_path, "autre.fountain", fountain_text))
    typed_lines = [
        (segment.element_type, analyzed_script.loaded_script.lines[line.line_index].text)
        for line in analyzed_script.classified_lines
        for segment in line.segments[:1]
    ]
    assert typed_lines == [
        (Type.NOTE, "Title: Le hangar"),
        (Type.NOTE, "Author: Quelqu'un"),
        (Type.SCENE, "INT. HANGAR - NUIT"),
        (Type.INDICATION, "Les alarmes hurlent dans tout le hangar."),  # action: typed by its keywords (none)
        (Type.CHARACTER, "NELI"),
        (Type.INDICATION, "(essoufflée)"),
        (Type.DIALOG, "Par ici !"),
        (Type.SOUND_DESIGN, "Une porte claque"),
        (Type.NOTE, "à revoir"),
    ]
    assert analyzed_script.character_names == ("NELI",)


def test_formatted_words_survive_a_fountain_round_trip(tmp_path: Path):
    formatted_elements = [
        ScriptElement(Type.CHARACTER, "Neli"),
        ScriptElement(
            Type.DIALOG,
            "Il est très fort (hurlant) et seul, 5 * 3_000.",
            inline_segments=(InlineSegment(17, 26, Type.INDICATION),),
            runs=(
                TextRun(7, 11, is_bold=True),
                TextRun(12, 16, is_italic=True, is_bold=True),
                TextRun(30, 34, is_underlined=True),
            ),
        ),
    ]
    fountain_path = tmp_path / "formatted.fountain"

    save_fountain_file(fountain_path, formatted_elements)
    read_back_elements = build_script_elements(analyze_script(fountain_path))

    assert "**très** ***fort***" in fountain_path.read_text(encoding="utf-8")
    assert read_back_elements[1].text == formatted_elements[1].text
    assert read_back_elements[1].runs == formatted_elements[1].runs
    assert read_back_elements[1].inline_segments == formatted_elements[1].inline_segments
