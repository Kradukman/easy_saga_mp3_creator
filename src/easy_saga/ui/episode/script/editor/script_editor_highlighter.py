"""Draw the editor lines in the chosen page layout: capitals, bold, italic, underline.

Done by a syntax highlighter, not by document formats, so a layout change is never an
undo step and the typed text keeps its own case ("Coquelicot" shown as COQUELICOT).
In the original formatting layout, the source file formatting of the words is drawn instead.
"""

from PySide6.QtGui import QColor, QFont, QPalette, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import TextRun
from easy_saga.ui.episode.script.editor.editor_block_properties import list_inline_ranges, list_source_runs, read_line_state
from easy_saga.ui.episode.script.script_highlighter import get_element_type_color, is_dark_palette
from easy_saga.core.episode.script.editing.page_layouts import (
    US_PODCAST_LAYOUT,
    ElementPageFormat,
    ScriptPageLayout,
    get_element_page_format,
)


class ScriptEditorHighlighter(QSyntaxHighlighter):
    """Applies the layout's text style to each line, and colors the typed words of dialogs."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._page_layout = US_PODCAST_LAYOUT
        self._is_dark = False
        self._dimmed_color = QColor("#888888")

    def set_page_layout(self, page_layout: ScriptPageLayout) -> None:
        """Use this layout; the editor re-highlights once its block formats are updated too."""
        self._page_layout = page_layout

    def set_palette(self, palette: QPalette) -> None:
        self._is_dark = is_dark_palette(palette)
        self._dimmed_color = palette.color(QPalette.ColorRole.PlaceholderText)
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        """Called by Qt for each changed line: style of its type, then its typed words."""
        block = self.currentBlock()
        line_state = read_line_state(block)
        element_format = get_element_page_format(self._page_layout, line_state.element_type, line_state.is_in_speech)
        line_char_format = self._build_char_format(element_format)
        self.setFormat(0, len(text), line_char_format)
        if self._page_layout.uses_source_formatting:
            for text_run in list_source_runs(block):
                self.setFormat(text_run.start, text_run.end - text_run.start, _build_source_char_format(line_char_format, text_run))
        for start, end, inline_type in list_inline_ranges(block):
            self.setFormat(start, end - start, self._build_inline_char_format(line_char_format, inline_type))

    def _build_char_format(self, element_format: ElementPageFormat) -> QTextCharFormat:
        char_format = QTextCharFormat()
        if element_format.is_all_caps:
            char_format.setFontCapitalization(QFont.Capitalization.AllUppercase)
        if element_format.is_bold:
            char_format.setFontWeight(QFont.Weight.Bold)
        char_format.setFontItalic(element_format.is_italic)
        char_format.setFontUnderline(element_format.is_underlined)
        if element_format.is_dimmed:
            char_format.setForeground(self._dimmed_color)
        return char_format

    def _build_inline_char_format(self, line_char_format: QTextCharFormat, inline_type: ScriptElementType) -> QTextCharFormat:
        """Typed words of a dialog: italic, in the color of their type."""
        inline_char_format = QTextCharFormat(line_char_format)
        inline_char_format.setFontItalic(True)
        type_color = get_element_type_color(inline_type, self._is_dark)
        if type_color is not None:
            inline_char_format.setForeground(type_color)
        return inline_char_format


def _build_source_char_format(line_char_format: QTextCharFormat, text_run: TextRun) -> QTextCharFormat:
    """The line format with the words' formatting from the source file."""
    source_char_format = QTextCharFormat(line_char_format)
    if text_run.is_bold:
        source_char_format.setFontWeight(QFont.Weight.Bold)
    source_char_format.setFontItalic(text_run.is_italic or line_char_format.fontItalic())
    source_char_format.setFontUnderline(text_run.is_underlined or line_char_format.fontUnderline())
    if text_run.font_family:
        source_char_format.setFontFamilies([text_run.font_family])
    if text_run.font_size > 0:
        source_char_format.setFontPointSize(text_run.font_size)
    return source_char_format
