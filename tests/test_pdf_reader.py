"""Reading PDF scripts: centered and indented lines, lines wrapped out of a paragraph, the fonts of the runs."""

from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QPageSize, QPainter, QPdfWriter

from easy_saga.core.episode.script.loading.script_loader import load_script
from script_reader_fixtures import LONG_DIALOG_LINE, _find_line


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
