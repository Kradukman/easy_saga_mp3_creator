"""Draw the editor lines in the chosen page layout, then the user's formatting on top.

Done by a syntax highlighter, not by document formats, so a layout change is never an
undo step and the typed text keeps its own case ("Coquelicot" shown as COQUELICOT).
In the original formatting layout, the source file formatting of the words is drawn too.
Layers, each over the previous one: the layout's style of the line type (with its text format and
the episode's changes), the format of a setup's cues, a character's name format in cue lines,
then the user's own formatted letters. Last, the spelling issues of dialog lines are underlined (red: a word,
blue: spacing), outside the directions typed inside the dialog.
"""

import re
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPalette, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.core.episode.script.dialog_spelling import SPELLING, SpellingIssue
from easy_saga.core.episode.script.line_types import is_cue_type, is_dialog_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern, name_key
from easy_saga.core.episode.script.script_line import TextRun
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    list_format_runs,
    list_inline_ranges,
    list_source_runs,
    read_line_state,
)
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.episode.script.line_type_presentation import get_type_color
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
        self._dimmed_color = current_tokens().color("text_muted")
        self._character_name_patterns: list[tuple[re.Pattern, TextFormat]] = []
        self._cue_formats: dict[str, TextFormat] = {}
        self._find_spelling_issues: Callable[[str], list[SpellingIssue]] | None = None

    def set_spelling_check(self, find_issues: Callable[[str], list[SpellingIssue]] | None) -> None:
        """Underline what `find_issues` finds in the dialog lines (None: nothing); the editor highlights again."""
        self._find_spelling_issues = find_issues

    def set_name_formats(self, character_formats: dict[str, TextFormat], cue_formats: dict[str, TextFormat]) -> None:
        """Formats of characters' names (by normalized name) and of whole cues (by normalized cue text: setup cues)."""
        self._character_name_patterns = [
            (build_whole_word_pattern((character_key,)), text_format)
            for character_key, text_format in character_formats.items()
        ]
        self._cue_formats = dict(cue_formats)  # the editor draws the lines again

    def set_page_layout(self, page_layout: ScriptPageLayout) -> None:
        """Use this layout; the editor re-highlights once its block formats are updated too."""
        self._page_layout = page_layout

    def set_palette(self, palette: QPalette) -> None:
        """Color the text for that palette (dark or light), then again every line."""
        self._is_dark = is_dark_palette(palette)
        self._dimmed_color = palette.color(QPalette.ColorRole.PlaceholderText)
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        """Called by Qt for each changed line: style of its type, then its typed words."""
        block = self.currentBlock()
        line_state = read_line_state(block)
        element_format = get_element_page_format(self._page_layout, line_state.element_type, line_state.is_in_speech)
        line_char_format = self._build_char_format(element_format)
        apply_text_format(line_char_format, self._page_layout.text_formats.get(line_state.element_type, TextFormat()))
        self.setFormat(0, len(text), line_char_format)
        if self._page_layout.uses_source_formatting:
            for text_run in list_source_runs(block):
                self.setFormat(
                    text_run.start, text_run.end - text_run.start, _build_source_char_format(line_char_format, text_run)
                )
        for start, end, inline_type in list_inline_ranges(block):
            self.setFormat(start, end - start, self._build_inline_char_format(line_char_format, inline_type))
        if is_cue_type(line_state.element_type):
            self._draw_cue_formats(text)
        for format_run in list_format_runs(block):
            self._add_format(format_run.start, format_run.end, format_run.text_format)
        if self._find_spelling_issues is not None and is_dialog_type(line_state.element_type):
            self._underline_spelling_issues(text, list_inline_ranges(block))

    def _underline_spelling_issues(self, text: str, inline_ranges: list[tuple[int, int, ScriptElementType]]) -> None:
        """A wavy underline under each issue, letter by letter so the formats below stay (directions skipped)."""
        for issue in self._find_spelling_issues(text):
            if any(start <= issue.start < end for start, end, _inline_type in inline_ranges):
                continue
            underline_color = current_tokens().color("danger" if issue.kind == SPELLING else "accent")
            for position in range(issue.start, max(issue.end, issue.start + 1)):
                char_format = self.format(position)
                char_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
                char_format.setUnderlineColor(underline_color)
                self.setFormat(position, 1, char_format)

    def _draw_cue_formats(self, text: str) -> None:
        """A setup's format on the whole cue, then each formatted character's name."""
        cue_format = self._cue_formats.get(name_key(text))
        if cue_format is not None:
            self._add_format(0, len(text), cue_format)
        for name_pattern, name_format in self._character_name_patterns:
            for name_match in name_pattern.finditer(text):
                self._add_format(name_match.start(), name_match.end(), name_format)

    def _add_format(self, start: int, end: int, text_format: TextFormat) -> None:
        """Put `text_format` over what is drawn there already (letter by letter: the layers differ inside)."""
        for position in range(start, end):
            layered_format = QTextCharFormat(self.format(position))
            apply_text_format(layered_format, text_format)
            self.setFormat(position, 1, layered_format)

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

    def _build_inline_char_format(
        self, line_char_format: QTextCharFormat, inline_type: ScriptElementType
    ) -> QTextCharFormat:
        """Typed words of a dialog: italic, in the color of their type."""
        inline_char_format = QTextCharFormat(line_char_format)
        inline_char_format.setFontItalic(True)
        type_color = get_type_color(inline_type, self._is_dark)
        if type_color is not None:
            inline_char_format.setForeground(type_color)
        return inline_char_format


def apply_text_format(char_format: QTextCharFormat, text_format: TextFormat) -> None:
    """Change the character format where the text format says something."""
    if text_format.font_family:
        char_format.setFontFamilies([text_format.font_family])
    if text_format.font_size > 0:
        char_format.setFontPointSize(text_format.font_size)
    if text_format.is_bold is not None:
        char_format.setFontWeight(QFont.Weight.Bold if text_format.is_bold else QFont.Weight.Normal)
    if text_format.is_italic is not None:
        char_format.setFontItalic(text_format.is_italic)
    if text_format.is_underlined is not None:
        char_format.setFontUnderline(text_format.is_underlined)
    if text_format.is_strikethrough is not None:
        char_format.setFontStrikeOut(text_format.is_strikethrough)
    if text_format.text_color:
        char_format.setForeground(QColor(text_format.text_color))
    if text_format.background_color:
        char_format.setBackground(QColor(text_format.background_color))


def read_shown_format(char_format: QTextCharFormat) -> TextFormat:
    """How a drawn character format looks, as a TextFormat (every attribute said, for the toolbar)."""
    font_families = char_format.fontFamilies() or []
    return TextFormat(
        font_family=font_families[0] if font_families else "",
        font_size=char_format.fontPointSize(),
        is_bold=char_format.fontWeight() >= QFont.Weight.Bold,
        is_italic=char_format.fontItalic(),
        is_underlined=char_format.fontUnderline(),
        is_strikethrough=char_format.fontStrikeOut(),
        text_color=_read_brush_color(char_format.foreground()),
        background_color=_read_brush_color(char_format.background()),
    )


def _read_brush_color(brush: QBrush) -> str:
    return brush.color().name() if brush.style() != Qt.BrushStyle.NoBrush else ""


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
