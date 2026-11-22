"""Reading Final Draft (.fdx) scripts: the element types, layout clues and styles of each line."""

from pathlib import Path

from easy_saga.core.episode.script.loading.script_loader import load_script
from easy_saga.core.episode.script.script_line import TextRun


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
