"""Reading OpenDocument (.odt) scripts: the layout clues and the formatted runs of each line."""

from pathlib import Path

from odf.opendocument import OpenDocumentText
from odf.style import ParagraphProperties, Style, TextProperties
from odf.text import P, Span

from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_line import TextRun
from script_reader_fixtures import _find_line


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
