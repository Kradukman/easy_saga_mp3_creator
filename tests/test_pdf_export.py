"""Tests for the PDF export of script elements (layout and formatting kept)."""

from pathlib import Path

from easy_saga.core.episode.script.editing.page_layouts import BBC_RADIO_LAYOUT, US_PODCAST_LAYOUT
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.ui.episode.script.editor.pdf_export import _build_page_layout, save_pdf_file
from easy_saga.ui.episode.script.editor.script_page_layouts import get_default_script_font


def test_a_pdf_is_written(qtbot, tmp_path: Path):
    pdf_path = tmp_path / "scene.pdf"
    elements = [
        ScriptElement(Type.SCENE, "SEQUENCE 01"),
        ScriptElement(Type.CHARACTER, "Tyfus"),
        ScriptElement(Type.DIALOG, "Bien dormi.", format_runs=(FormatRun(5, 10, TextFormat(is_italic=True)),)),
    ]

    save_pdf_file(
        pdf_path, elements, US_PODCAST_LAYOUT, get_default_script_font(), {"tyfus": TextFormat(is_bold=True)}, {}
    )

    read_lines = [line for line in load_script(pdf_path).lines if line.text.strip()]
    assert [line.text.strip() for line in read_lines] == ["SEQUENCE 01", "TYFUS", "Bien dormi.", "1"]  # page 1
    assert all(text_run.is_bold for text_run in read_lines[1].runs)  # the character's format


def test_the_page_follows_the_layout_text_width():
    letter_layout = _build_page_layout(US_PODCAST_LAYOUT.text_width)
    a4_layout = _build_page_layout(BBC_RADIO_LAYOUT.text_width)

    assert letter_layout.pageSize().id() == letter_layout.pageSize().PageSizeId.Letter
    assert a4_layout.pageSize().id() == a4_layout.pageSize().PageSizeId.A4
