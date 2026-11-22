"""Reading Word (.docx) scripts: the layout clues and the formatted runs of each line."""

from pathlib import Path

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from easy_saga.core.episode.script.loading.script_loader import load_script
from script_reader_fixtures import LONG_DIALOG_LINE, _find_line, _get_run_texts


def test_docx_keeps_alignment_bold_italic_indent_and_style(tmp_path: Path):
    document = docx.Document()
    character_style = document.styles.add_style("Character", WD_STYLE_TYPE.PARAGRAPH)
    character_style.font.bold = True
    character_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_paragraph("DUPONT", style="Character")
    indication_paragraph = document.add_paragraph()
    indication_paragraph.paragraph_format.left_indent = Cm(2)
    indication_paragraph.add_run("(en chuchotant)").italic = True
    document.add_paragraph(LONG_DIALOG_LINE)
    script_path = tmp_path / "script.docx"
    document.save(str(script_path))

    script_lines = load_script(script_path).lines

    character_line = _find_line(script_lines, "DUPONT")
    assert character_line.is_centered and character_line.is_bold and character_line.is_all_caps
    assert character_line.style_name == "Character"
    indication_line = _find_line(script_lines, "(en chuchotant)")
    assert indication_line.is_italic and indication_line.is_indented and not indication_line.is_bold
    dialog_line = _find_line(script_lines, LONG_DIALOG_LINE)
    assert not (dialog_line.is_centered or dialog_line.is_bold or dialog_line.is_indented)


def test_docx_keeps_bold_italic_underline_and_font_of_runs(tmp_path: Path):
    document = docx.Document()
    paragraph = document.add_paragraph("Il est ")
    paragraph.add_run("très").bold = True
    paragraph.add_run(" ")
    italic_run = paragraph.add_run("fort")
    italic_run.italic = True
    italic_run.font.name = "Courier New"
    italic_run.font.size = Pt(14)
    paragraph.add_run(" et ")
    paragraph.add_run("seul").underline = True
    script_path = tmp_path / "script.docx"
    document.save(str(script_path))

    script_line = load_script(script_path).lines[0]

    assert _get_run_texts(script_line) == ["très", "fort", "seul"]
    bold_run, italic_run_read, underlined_run = script_line.runs
    assert bold_run.is_bold and not bold_run.is_italic
    assert italic_run_read.is_italic and italic_run_read.font_family == "Courier New"
    assert italic_run_read.font_size == 14
    assert underlined_run.is_underlined
