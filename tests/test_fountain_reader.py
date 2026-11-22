"""Reading Fountain scripts: the line types of files from other tools, and emphasis as formatted runs."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from script_elements_fixtures import _write_script
from script_reader_fixtures import _get_run_texts


def test_fountain_emphasis_becomes_runs_and_leaves_the_text(tmp_path: Path):
    script_path = tmp_path / "script.fountain"
    script_path.write_text("!Il est *très* **fort** et _seul_, 5 * 3 = 15 \\*ok\n", encoding="utf-8")

    script_line = load_script(script_path).lines[0]

    assert script_line.text == "Il est très fort et seul, 5 * 3 = 15 *ok"
    assert _get_run_texts(script_line) == ["très", "fort", "seul"]
    assert [(text_run.is_italic, text_run.is_bold, text_run.is_underlined) for text_run in script_line.runs] == [
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ]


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
