"""Tests for the exports (Word, OpenDocument, Final Draft, RTF, Markdown and plain text): reading a written file back
gives the same line types."""

from pathlib import Path

import pytest

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.editing.docx_writer import save_docx_file
from easy_saga.core.episode.script.editing.fdx_writer import save_fdx_file, write_fdx_text
from easy_saga.core.episode.script.editing.odt_writer import save_odt_file
from easy_saga.core.episode.script.editing.plain_text_writer import (
    save_markdown_file,
    save_plain_text_file,
    write_plain_text,
)
from easy_saga.core.episode.script.editing.rtf_writer import save_rtf_file
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, build_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.script_line import TextRun


def _build_elements() -> list[ScriptElement]:
    """A scene with three exchanges: dialog, a direction in a speech, a sound between speeches, music."""
    script_elements = [ScriptElement(Type.SCENE, "SEQUENCE 01")]
    for _exchange in range(3):
        script_elements += [
            ScriptElement(Type.CHARACTER, "NELI"),
            ScriptElement(Type.DIALOG, "Par ici, vite."),
            ScriptElement(Type.INDICATION, "essoufflée", is_in_speech=True),
            ScriptElement(Type.DIALOG, "On y va."),
            ScriptElement(Type.SOUND_DESIGN, "Une porte claque"),
            ScriptElement(Type.CHARACTER, "KERGAN"),
            ScriptElement(Type.DIALOG, "J'arrive !"),
            ScriptElement(Type.MUSIC, "Générique de fin"),
        ]
    return script_elements


@pytest.mark.parametrize(
    ("file_name", "save_file"),
    [
        ("episode.docx", save_docx_file),
        ("episode.fdx", save_fdx_file),
        ("episode.odt", save_odt_file),
        ("episode.rtf", save_rtf_file),
        ("episode.txt", save_plain_text_file),
        ("episode.md", save_markdown_file),
    ],
)
def test_a_written_script_reads_back_with_the_same_types(tmp_path: Path, file_name: str, save_file):
    script_elements = _build_elements()
    script_path = tmp_path / file_name

    save_file(script_path, script_elements)
    read_elements = build_script_elements(analyze_script(script_path))

    assert [(element.element_type, element.is_in_speech) for element in read_elements] == [
        (element.element_type, element.is_in_speech) for element in script_elements
    ]
    assert [element.text for element in read_elements][:3] == ["SEQUENCE 01", "NELI", "Par ici, vite."]


def test_the_text_export_looks_like_a_script_page():
    written_text = write_plain_text(_build_elements()[:6])

    assert written_text.splitlines() == [
        "SEQUENCE 01",
        "",
        "NELI",
        "Par ici, vite.",
        "(essoufflée)",
        "On y va.",
        "",
        "(SFX: Une porte claque)",
    ]


def test_final_draft_keeps_bold_and_italic_words():
    bold_element = ScriptElement(Type.DIALOG, "Vraiment pas.", runs=(TextRun(0, 8, is_bold=True, is_italic=True),))

    fdx_text = write_fdx_text([ScriptElement(Type.CHARACTER, "NELI"), bold_element])

    assert '<Text Style="Bold+Italic">Vraiment</Text>' in fdx_text
    assert '<Paragraph Type="Dialogue">' in fdx_text


def test_markdown_headings_are_scenes_and_a_level_one_title_stays_the_title(tmp_path: Path):
    script_path = tmp_path / "episode.md"
    save_markdown_file(script_path, _build_elements())
    assert script_path.read_text(encoding="utf-8").startswith("## SEQUENCE 01\n")
    script_path.write_text("# Mon titre\n\n" + script_path.read_text(encoding="utf-8"), encoding="utf-8")

    read_elements = build_script_elements(analyze_script(script_path))

    assert [(element.element_type, element.text) for element in read_elements][:2] == [
        (Type.NOTE, "Mon titre"),  # front matter, shown as a note in the editor
        (Type.SCENE, "SEQUENCE 01"),
    ]


def test_libreoffice_keeps_the_page_look_and_the_bold_words(tmp_path: Path):
    script_path = tmp_path / "episode.odt"
    bold_element = ScriptElement(Type.DIALOG, "Vraiment pas.", runs=(TextRun(0, 8, is_bold=True),))

    save_odt_file(script_path, [ScriptElement(Type.CHARACTER, "NELI"), bold_element])

    read_lines = [line for line in analyze_script(script_path).loaded_script.lines if line.text]
    assert read_lines[0].is_centered and read_lines[1].is_indented
    assert [(run.start, run.end, run.is_bold) for run in read_lines[1].runs if run.is_bold] == [(0, 8, True)]


def test_rtf_keeps_accents_braces_and_emoji(tmp_path: Path):
    script_path = tmp_path / "episode.rtf"
    dialog_text = "Ça va { très } bien… 😀 \\o/"
    save_rtf_file(script_path, [ScriptElement(Type.CHARACTER, "ÉLISE"), ScriptElement(Type.DIALOG, dialog_text)] * 3)

    read_texts = [element.text for element in build_script_elements(analyze_script(script_path))]

    assert read_texts[:2] == ["ÉLISE", dialog_text]
