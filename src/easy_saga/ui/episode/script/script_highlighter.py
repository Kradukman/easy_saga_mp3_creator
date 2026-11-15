"""Color the script text by element type (character, dialog, sound design…), and the character highlight.

Each text block of the QPlainTextEdit is one script line, so the classified
segments of line N are applied to block N. Qt only re-highlights the blocks that
change, which keeps long scripts fast.

The character highlight (names of the characters selected in the navigator) is drawn as extra
selections on top: a background color, without touching the document or the type colors.
"""

from collections.abc import Callable

from PySide6.QtGui import QColor, QFont, QPalette, QSyntaxHighlighter, QTextBlock, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import QTextEdit

from easy_saga.core.episode.script.analysis.ai_type_refinement import AI_RULE_NAMES
from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.classified_script import ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.script_element_type import ScriptElementType

# Element type -> (color on a light background, color on a dark background). Dialog keeps the text color.
_ELEMENT_TYPE_COLORS = {
    ScriptElementType.SCENE: ("#0b7a3b", "#7ee2a8"),
    ScriptElementType.CHARACTER: ("#1f5fbf", "#7fb2ff"),
    ScriptElementType.INDICATION: ("#6b6b6b", "#a8a8a8"),
    ScriptElementType.SOUND_DESIGN: ("#c25e00", "#ffa657"),
    ScriptElementType.MUSIC: ("#8a3ab9", "#d2a8ff"),
    ScriptElementType.NOTE: ("#9a9a9a", "#7a7a7a"),
    ScriptElementType.FRONT_MATTER: ("#9a9a9a", "#7a7a7a"),
}
_BOLD_ELEMENT_TYPES = {ScriptElementType.SCENE, ScriptElementType.CHARACTER}
_ITALIC_ELEMENT_TYPES = {ScriptElementType.INDICATION, ScriptElementType.NOTE}
# Underline color of segments the classifier was not sure about.
_DOUBTFUL_UNDERLINE_COLOR = "#e0a000"


def is_dark_palette(palette: QPalette) -> bool:
    """True when the window background is dark (dark mode)."""
    return palette.color(QPalette.ColorRole.Window).lightness() < 128


def get_element_type_color(element_type: ScriptElementType, is_dark: bool) -> QColor | None:
    """Return the display color of a type for the current mode, or None to keep the text color."""
    color_pair = _ELEMENT_TYPE_COLORS.get(element_type)
    if color_pair is None:
        return None
    return QColor(color_pair[1] if is_dark else color_pair[0])


def build_highlight_selections(
    highlight_ranges: list[HighlightRange], find_block: Callable[[int], QTextBlock]
) -> list[QTextEdit.ExtraSelection]:
    """Extra selections coloring the ranges; `find_block` gives the text block of a range's `line_index`.

    Each range gives its text color (black on the light highlight colors, also in dark mode).
    """
    highlight_selections = []
    for highlight_range in highlight_ranges:
        block = find_block(highlight_range.line_index)
        if not block.isValid():
            continue
        block_length = len(block.text())
        range_cursor = QTextCursor(block)
        range_cursor.setPosition(block.position() + min(highlight_range.start, block_length))
        range_cursor.setPosition(block.position() + min(highlight_range.end, block_length), QTextCursor.MoveMode.KeepAnchor)
        highlight_selection = QTextEdit.ExtraSelection()
        highlight_selection.cursor = range_cursor
        highlight_selection.format.setBackground(QColor(highlight_range.color))
        highlight_selection.format.setForeground(QColor(highlight_range.text_color))
        highlight_selections.append(highlight_selection)
    return highlight_selections


class ScriptHighlighter(QSyntaxHighlighter):
    """Applies one text format per element type to the classified segments of each line."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._classified_lines: tuple[ClassifiedLine, ...] = ()
        self._formats_by_type: dict[ScriptElementType, QTextCharFormat] = {}
        self._doubtful_formats_by_type: dict[ScriptElementType, QTextCharFormat] = {}
        self._ai_formats_by_type: dict[ScriptElementType, QTextCharFormat] = {}

    def set_classified_lines(self, classified_lines: tuple[ClassifiedLine, ...]) -> None:
        """Use these segments (one entry per text block) and redraw."""
        self._classified_lines = classified_lines
        self.rehighlight()

    def update_colors(self, palette: QPalette) -> None:
        """Rebuild the formats for light or dark mode and redraw."""
        is_dark = is_dark_palette(palette)
        self._formats_by_type = {element_type: _build_format(element_type, is_dark) for element_type in ScriptElementType}
        self._doubtful_formats_by_type = {
            element_type: _with_doubtful_underline(text_format)
            for element_type, text_format in self._formats_by_type.items()
        }
        self._ai_formats_by_type = {
            element_type: _with_ai_underline(text_format) for element_type, text_format in self._formats_by_type.items()
        }
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        """Called by Qt for each visible block: color its segments."""
        line_index = self.currentBlock().blockNumber()
        if line_index >= len(self._classified_lines) or not self._formats_by_type:
            return
        for segment in self._classified_lines[line_index].segments:
            formats_by_type = self._get_formats_for(segment)
            self.setFormat(segment.start, segment.end - segment.start, formats_by_type[segment.element_type])

    def _get_formats_for(self, segment: ClassifiedSegment) -> dict[ScriptElementType, QTextCharFormat]:
        """To check (amber dots) wins over typed by AI (dashes in the type color) over plain."""
        if segment.is_doubtful:
            return self._doubtful_formats_by_type
        if segment.rule_name in AI_RULE_NAMES:
            return self._ai_formats_by_type
        return self._formats_by_type


def _build_format(element_type: ScriptElementType, is_dark: bool) -> QTextCharFormat:
    """Color, weight and slant of one element type."""
    text_format = QTextCharFormat()
    color = get_element_type_color(element_type, is_dark)
    if color is not None:
        text_format.setForeground(color)
    if element_type in _BOLD_ELEMENT_TYPES:
        text_format.setFontWeight(QFont.Weight.Bold)
    if element_type in _ITALIC_ELEMENT_TYPES:
        text_format.setFontItalic(True)
    return text_format


def _with_doubtful_underline(text_format: QTextCharFormat) -> QTextCharFormat:
    """Copy of the format with a dotted underline, to show the segment needs review."""
    doubtful_format = QTextCharFormat(text_format)
    doubtful_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
    doubtful_format.setUnderlineColor(QColor(_DOUBTFUL_UNDERLINE_COLOR))
    return doubtful_format


def _with_ai_underline(text_format: QTextCharFormat) -> QTextCharFormat:
    """Copy of the format with a dashed underline in the text color: the type was chosen by the AI."""
    ai_format = QTextCharFormat(text_format)
    ai_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DashUnderline)
    return ai_format
