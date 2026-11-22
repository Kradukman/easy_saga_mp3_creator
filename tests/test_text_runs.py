"""Tests that readers keep the rich formatting of each part of a line (text runs)."""

from pathlib import Path

import docx
from docx.shared import Pt
from odf.opendocument import OpenDocumentText
from odf.style import Style, TextProperties
from odf.text import P, Span
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QPageSize, QPainter, QPdfWriter

from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_line import ScriptLine, TextRun, clip_text_runs, locate_text_runs


def _get_run_texts(script_line: ScriptLine) -> list[str]:
    return [script_line.text[text_run.start : text_run.end] for text_run in script_line.runs]


def test_locate_text_runs_skips_plain_pieces_and_joins_same_formats():
    bold_format = TextRun(0, 0, is_bold=True)
    formatted_pieces = [("Il est ", TextRun(0, 0)), ("très", bold_format), (" ", bold_format), ("fort", bold_format)]

    text_runs = locate_text_runs("Il est très fort", formatted_pieces)

    assert text_runs == (TextRun(7, 16, is_bold=True),)


def test_locate_text_runs_ignores_pieces_missing_from_the_text():
    italic_format = TextRun(0, 0, is_italic=True)

    text_runs = locate_text_runs("Bonjour", [("caché", italic_format), ("jour", italic_format)])

    assert text_runs == (TextRun(3, 7, is_italic=True),)


def test_soft_line_breaks_split_the_runs():
    script_line = ScriptLine(text="NELI\nOh non", runs=(TextRun(0, 4, is_bold=True), TextRun(8, 11, is_italic=True)))

    first_line, second_line = script_line.split_soft_line_breaks()

    assert first_line.runs == (TextRun(0, 4, is_bold=True),)
    assert second_line.runs == (TextRun(3, 6, is_italic=True),)
    assert clip_text_runs(script_line.runs, 2, 9) == (TextRun(0, 2, is_bold=True), TextRun(6, 7, is_italic=True))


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


def test_odt_keeps_span_formatting(tmp_path: Path):
    document = OpenDocumentText()
    bold_text_style = Style(name="T1", family="text")
    bold_text_style.addElement(TextProperties(fontweight="bold", fontsize="14pt"))
    document.automaticstyles.addElement(bold_text_style)
    paragraph = P(text="Il est ")
    paragraph.addElement(Span(stylename=bold_text_style, text="très"))
    paragraph.addText(" fort")
    document.text.addElement(paragraph)
    script_path = tmp_path / "script.odt"
    document.save(str(script_path))

    script_line = load_script(script_path).lines[0]

    assert script_line.text == "Il est très fort"
    assert script_line.runs == (TextRun(7, 11, is_bold=True, font_size=14),)


def test_fdx_keeps_text_styles_font_and_size(tmp_path: Path):
    script_path = tmp_path / "script.fdx"
    script_path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<FinalDraft DocumentType="Script" Version="5">
  <Content>
    <Paragraph Type="Dialogue"><Text>Il est </Text><Text Style="Bold+Underline" Font="Courier" Size="12">très</Text><Text> fort.</Text></Paragraph>
  </Content>
</FinalDraft>""",
        encoding="utf-8",
    )

    script_line = load_script(script_path).lines[0]

    assert script_line.runs == (TextRun(7, 11, is_bold=True, is_underlined=True, font_family="Courier", font_size=12),)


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


def test_pdf_runs_follow_the_fonts_of_the_characters(tmp_path: Path, qapp):
    script_path = tmp_path / "script.pdf"
    pdf_writer = QPdfWriter(str(script_path))
    pdf_writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    painter = QPainter(pdf_writer)
    bold_font = QFont("Helvetica", 12)
    bold_font.setBold(True)
    painter.setFont(bold_font)
    painter.drawText(QRect(600, 400, 3000, 200), Qt.AlignmentFlag.AlignLeft, "DUPONT")
    painter.end()

    script_line = load_script(script_path).lines[0]

    assert script_line.runs
    assert script_line.runs[0].start == 0 and script_line.runs[-1].end == len(script_line.text)
    assert all(text_run.font_size > 0 for text_run in script_line.runs)
    assert all(text_run.is_bold for text_run in script_line.runs)
