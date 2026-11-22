"""Tests for the script loader (core/episode/script/loading): one test per supported script format."""

from pathlib import Path

import docx
import pytest
from odf.opendocument import OpenDocumentText
from odf.text import H, P
from PySide6.QtGui import QPageSize, QPainter, QPdfWriter

from easy_saga.core.episode.script.loading.script_loader import (
    SUPPORTED_SCRIPT_EXTENSIONS,
    UnsupportedScriptFormatError,
    is_supported_script_file,
    load_script,
)

SAMPLE_SCRIPT_LINES = ["CHAPITRE 1", "DUPONT", "Bonjour, c'est l'été !"]
SAMPLE_SCRIPT_TEXT = "\n".join(SAMPLE_SCRIPT_LINES)


@pytest.mark.parametrize("extension", ["txt", "md", "fountain"])
def test_load_plain_text_utf8(tmp_path: Path, extension: str):
    script_path = tmp_path / f"script.{extension}"
    script_path.write_text(SAMPLE_SCRIPT_TEXT, encoding="utf-8")

    loaded_script = load_script(script_path)

    assert loaded_script.text == SAMPLE_SCRIPT_TEXT
    assert loaded_script.file_format == extension
    assert loaded_script.source_path == script_path


def test_load_plain_text_windows_cp1252_with_crlf(tmp_path: Path):
    script_path = tmp_path / "script.txt"
    script_path.write_bytes("\r\n".join(SAMPLE_SCRIPT_LINES).encode("cp1252"))

    assert load_script(script_path).text == SAMPLE_SCRIPT_TEXT


def test_load_docx(tmp_path: Path):
    document = docx.Document()
    for line in SAMPLE_SCRIPT_LINES:
        document.add_paragraph(line)
    script_path = tmp_path / "script.docx"
    document.save(str(script_path))

    assert load_script(script_path).text == SAMPLE_SCRIPT_TEXT


def test_load_odt(tmp_path: Path):
    document = OpenDocumentText()
    document.text.addElement(H(outlinelevel=1, text=SAMPLE_SCRIPT_LINES[0]))
    for line in SAMPLE_SCRIPT_LINES[1:]:
        document.text.addElement(P(text=line))
    script_path = tmp_path / "script.odt"
    document.save(str(script_path))

    assert load_script(script_path).text == SAMPLE_SCRIPT_TEXT


def test_load_fdx(tmp_path: Path):
    script_path = tmp_path / "script.fdx"
    script_path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<FinalDraft DocumentType="Script" Version="5">
  <Content>
    <Paragraph Type="Scene Heading"><Text>chapitre 1</Text></Paragraph>
    <Paragraph Type="Character"><Text>Dupont</Text></Paragraph>
    <Paragraph Type="Dialogue"><Text>Bonjour, </Text><Text>c'est l'été !</Text></Paragraph>
  </Content>
</FinalDraft>""",
        encoding="utf-8",
    )

    assert load_script(script_path).text == SAMPLE_SCRIPT_TEXT


def test_load_pdf(tmp_path: Path, qapp):
    script_path = tmp_path / "script.pdf"
    _write_pdf_with_lines(script_path, SAMPLE_SCRIPT_LINES)

    loaded_text = load_script(script_path).text

    for line in SAMPLE_SCRIPT_LINES:
        assert line in loaded_text


# "CHAPITRE 1", "DUPONT", "Bonjour, c'est l'été !" in RTF: one paragraph per \par, "é" as an escaped byte.
SAMPLE_RTF = (
    r"{\rtf1\ansi\ansicpg1252 {\fonttbl\f0 Helvetica;}\f0 CHAPITRE 1\par DUPONT\par Bonjour, c'est l'\'e9t\'e9 !\par}"
)


def test_load_rtf(tmp_path: Path):
    script_path = tmp_path / "script.rtf"
    script_path.write_text(SAMPLE_RTF, encoding="ascii")

    assert [line.text for line in load_script(script_path).lines if line.text] == SAMPLE_SCRIPT_LINES


def test_load_rtfd_bundle(tmp_path: Path):
    bundle_path = tmp_path / "script.rtfd"  # macOS TextEdit: a folder holding the text in TXT.rtf
    bundle_path.mkdir()
    (bundle_path / "TXT.rtf").write_text(SAMPLE_RTF, encoding="ascii")

    assert is_supported_script_file(bundle_path)
    assert [line.text for line in load_script(bundle_path).lines if line.text] == SAMPLE_SCRIPT_LINES


def test_unsupported_extension_is_rejected(tmp_path: Path):
    script_path = tmp_path / "song.mp3"
    script_path.write_bytes(b"")

    assert not is_supported_script_file(script_path)
    with pytest.raises(UnsupportedScriptFormatError):
        load_script(script_path)


def test_supported_extensions_match_the_feature_spec():
    expected_extensions = {"docx", "odt", "pdf", "txt", "md", "fountain", "fdx", "rtf", "rtfd"}
    assert set(SUPPORTED_SCRIPT_EXTENSIONS) == expected_extensions
    assert is_supported_script_file(Path("SCRIPT.DOCX"))


def _write_pdf_with_lines(pdf_path: Path, lines: list[str]) -> None:
    """Create a one-page PDF with real text (not an image) using Qt."""
    pdf_writer = QPdfWriter(str(pdf_path))
    pdf_writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    painter = QPainter(pdf_writer)
    line_height = painter.fontMetrics().height() * 2
    for line_index, line in enumerate(lines):
        painter.drawText(200, 400 + line_index * line_height, line)
    painter.end()
