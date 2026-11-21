"""Tests that readers keep the layout clues (centered, bold, italic, indent, style, type)."""

import textwrap
from pathlib import Path

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm
from odf.opendocument import OpenDocumentText
from odf.style import ParagraphProperties, Style, TextProperties
from odf.text import P, Span
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QPageSize, QPainter, QPdfWriter

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_line import ScriptLine

LONG_DIALOG_LINE = "Je te dis que la porte du grenier était ouverte quand je suis rentrée hier soir."


def _find_line(script_lines: tuple[ScriptLine, ...], text: str) -> ScriptLine:
    """Return the line with exactly this text (fails the test if it is missing)."""
    return next(script_line for script_line in script_lines if script_line.text == text)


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


def test_odt_keeps_alignment_bold_span_indent_and_style(tmp_path: Path):
    document = OpenDocumentText()
    character_style = Style(name="Character", displayname="Character", family="paragraph")
    document.styles.addElement(character_style)
    # LibreOffice direct formatting: automatic style "P1" whose parent is the writer's style.
    centered_character_style = Style(name="P1", family="paragraph", parentstylename="Character")
    centered_character_style.addElement(ParagraphProperties(textalign="center"))
    indented_style = Style(name="P2", family="paragraph")
    indented_style.addElement(ParagraphProperties(marginleft="2cm"))
    bold_text_style = Style(name="T1", family="text")
    bold_text_style.addElement(TextProperties(fontweight="bold"))
    for automatic_style in (centered_character_style, indented_style, bold_text_style):
        document.automaticstyles.addElement(automatic_style)
    character_paragraph = P(stylename=centered_character_style)
    character_paragraph.addElement(Span(stylename=bold_text_style, text="DUPONT"))
    document.text.addElement(character_paragraph)
    document.text.addElement(P(stylename=indented_style, text="[porte qui grince]"))
    script_path = tmp_path / "script.odt"
    document.save(str(script_path))

    script_lines = load_script(script_path).lines

    character_line = _find_line(script_lines, "DUPONT")
    assert character_line.is_centered and character_line.is_bold
    assert character_line.style_name == "Character"
    sound_design_line = _find_line(script_lines, "[porte qui grince]")
    assert sound_design_line.is_indented and not sound_design_line.is_bold


def test_fdx_keeps_element_type_alignment_and_styles(tmp_path: Path):
    script_path = tmp_path / "script.fdx"
    script_path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<FinalDraft DocumentType="Script" Version="5">
  <Content>
    <Paragraph Type="Character" Alignment="Center"><Text Style="Bold">Dupont</Text></Paragraph>
    <Paragraph Type="Parenthetical"><Text Style="Italic">(en chuchotant)</Text></Paragraph>
    <Paragraph Type="Dialogue"><Text>Viens ici.</Text></Paragraph>
  </Content>
</FinalDraft>""",
        encoding="utf-8",
    )

    script_lines = load_script(script_path).lines

    assert [script_line.source_element_type for script_line in script_lines] == [
        "Character",
        "Parenthetical",
        "Dialogue",
    ]
    assert script_lines[0].is_centered and script_lines[0].is_bold
    assert script_lines[1].is_italic and not script_lines[1].is_bold
    assert not script_lines[2].is_centered


def test_pdf_detects_centered_and_indented_lines(tmp_path: Path, qapp):
    script_path = tmp_path / "script.pdf"
    pdf_writer = QPdfWriter(str(script_path))
    pdf_writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    painter = QPainter(pdf_writer)
    margin = 600
    text_width = pdf_writer.width() - 2 * margin
    painter.drawText(QRect(margin, 400, text_width, 200), Qt.AlignmentFlag.AlignHCenter, "DUPONT")
    painter.drawText(QRect(margin + 1200, 700, text_width, 200), Qt.AlignmentFlag.AlignLeft, "(en chuchotant)")
    painter.drawText(QRect(margin, 1000, text_width, 200), Qt.AlignmentFlag.AlignLeft, LONG_DIALOG_LINE)
    painter.end()

    script_lines = load_script(script_path).lines

    character_line = _find_line(script_lines, "DUPONT")
    assert character_line.is_centered
    indication_line = _find_line(script_lines, "(en chuchotant)")
    assert indication_line.is_indented and not indication_line.is_centered
    dialog_line = _find_line(script_lines, LONG_DIALOG_LINE)
    assert not (dialog_line.is_centered or dialog_line.is_indented)


def test_pdf_marks_the_lines_wrapped_out_of_a_paragraph(tmp_path: Path, qapp):
    script_path = tmp_path / "script.pdf"
    pdf_writer = QPdfWriter(str(script_path))
    pdf_writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    painter = QPainter(pdf_writer)
    margin = 600
    text_width = pdf_writer.width() - 2 * margin
    long_paragraph = " ".join([LONG_DIALOG_LINE] * 6)
    wrapping_flags = Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
    painter.drawText(QRect(margin, 400, text_width, 2000), wrapping_flags, long_paragraph)
    painter.drawText(QRect(margin, 2600, text_width, 200), Qt.AlignmentFlag.AlignLeft, "Fin.")
    painter.drawText(QRect(margin, 2800, text_width, 200), Qt.AlignmentFlag.AlignLeft, "Suite.")
    painter.end()

    script_lines = [script_line for script_line in load_script(script_path).lines if not script_line.is_blank]

    paragraph_lines = script_lines[:-2]
    assert len(paragraph_lines) >= 3
    assert not paragraph_lines[0].continues_previous_line
    assert all(script_line.continues_previous_line for script_line in paragraph_lines[1:])
    # "Suite." would have fit after the short "Fin.": a new paragraph.
    assert not script_lines[-1].continues_previous_line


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
