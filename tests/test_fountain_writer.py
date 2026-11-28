"""Writing Fountain: readable text, and every line type and formatted word kept by a round trip."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.editing.fountain_writer import save_fountain_file, write_fountain_text
from easy_saga.core.episode.script.editing.script_elements import (
    InlineSegment,
    ScriptElement,
    build_script_elements,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.script_line import TextRun
from script_elements_fixtures import EDITED_ELEMENTS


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


def test_a_place_is_written_with_its_prefix_and_read_back(tmp_path):
    place_elements = [
        ScriptElement(Type.SCENE, "Scène 2 - La taverne"),
        ScriptElement(Type.PLACE, "Taverne pleine, le soir"),  # no keyword: only the "AMB:" prefix tells it
        ScriptElement(Type.CHARACTER, "Neli"),
        ScriptElement(Type.PLACE, "la salle se tait", is_in_speech=True),
        ScriptElement(Type.DIALOG, "Bonsoir."),
    ]
    fountain_path = tmp_path / "taverne.fountain"
    save_fountain_file(fountain_path, place_elements)
    assert "AMB: Taverne pleine, le soir" in fountain_path.read_text(encoding="utf-8")
    assert build_script_elements(analyze_script(fountain_path)) == place_elements
