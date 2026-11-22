"""Reading plain text scripts: no layout clues, and the lines cut by a hard wrap marked."""

import textwrap
from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.loading.script_loader import load_script
from script_reader_fixtures import LONG_DIALOG_LINE


def test_plain_text_lines_have_no_layout_clues(tmp_path: Path):
    script_path = tmp_path / "script.txt"
    script_path.write_text("DUPONT: (en chuchotant) Viens ici. [porte]\n\nMUSIQUE", encoding="utf-8")

    script_lines = load_script(script_path).lines

    assert len(script_lines) == 3
    assert script_lines[1].is_blank
    assert script_lines[2].is_all_caps
    assert not any(script_line.is_centered or script_line.is_bold for script_line in script_lines)


def test_hard_wrapped_text_marks_the_cut_lines(tmp_path: Path):
    wrapped_speech = textwrap.wrap("NELI -- " + " ".join([LONG_DIALOG_LINE] * 2), width=60)
    script_lines_text = []
    for _speech_number in range(3):
        script_lines_text += wrapped_speech + ["KERGAN -- Quoi ?", ""]
    script_path = tmp_path / "script.txt"
    script_path.write_text("\n".join(script_lines_text), encoding="utf-8")

    script_lines = load_script(script_path).lines

    assert [script_line.continues_previous_line for script_line in script_lines[: len(wrapped_speech)]] == (
        [False] + [True] * (len(wrapped_speech) - 1)
    )
    # The analysis joins the speech back, and keeps the next cue apart.
    analyzed_lines = [line.text for line in analyze_script(script_path).loaded_script.lines if not line.is_blank]
    assert analyzed_lines[:2] == [" ".join(wrapped_speech), "KERGAN -- Quoi ?"]


def test_text_of_whole_paragraphs_has_no_cut_lines(tmp_path: Path):
    script_path = tmp_path / "script.txt"
    script_path.write_text(f"NELI -- {LONG_DIALOG_LINE}\nKERGAN -- {LONG_DIALOG_LINE}\n", encoding="utf-8")

    assert not any(script_line.continues_previous_line for script_line in load_script(script_path).lines)
