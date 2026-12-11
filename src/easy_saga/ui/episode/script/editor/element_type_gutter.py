"""Narrow column on the left of the script editor showing the type of each line (CHAR, DIAL, SFX…).

With Tab changing types, the user must always see the current one. Only the visible
lines are painted, so long scripts stay fast.
"""

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QFont, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import QTextEdit, QWidget

from easy_saga.ui.episode.script.editor.editor_block_properties import read_line_state
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.theme.active_theme import current_theme
from easy_saga.ui.episode.script.line_type_presentation import get_type_color
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout

GUTTER_WIDTH = 52
_TAG_RIGHT_PADDING = 8
_TAG_FONT_SCALE = 0.75


class ElementTypeGutter(QWidget):
    """Paints the layout's tag of each visible line of `editor`, in the type color."""

    def __init__(self, editor: QTextEdit) -> None:
        super().__init__(editor)
        self._editor = editor
        self._page_layout = US_PODCAST_LAYOUT
        editor.verticalScrollBar().valueChanged.connect(self.update)
        editor.document().contentsChanged.connect(self.update)
        editor.cursorPositionChanged.connect(self.update)

    def set_page_layout(self, page_layout: ScriptPageLayout) -> None:
        """Draw the gutter for that page layout."""
        self._page_layout = page_layout
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.palette().color(QPalette.ColorRole.Window))
        tag_font = QFont(self.font())
        tag_font.setPointSizeF(tag_font.pointSizeF() * _TAG_FONT_SCALE)
        tag_font.setBold(True)
        painter.setFont(tag_font)
        is_dark = is_dark_palette(self.palette())
        fades_other_tags = current_theme().fades_secondary_text  # the Accessible theme keeps them readable
        current_block_number = self._editor.textCursor().blockNumber()
        document_layout = self._editor.document().documentLayout()
        scroll_offset = self._editor.verticalScrollBar().value()
        block = self._editor.cursorForPosition(QPoint(0, 0)).block()
        while block.isValid():
            block_rect = document_layout.blockBoundingRect(block)
            # Position of the text itself (after the space above the line), in viewport coordinates.
            line_top = block.layout().position().y() - scroll_offset
            if line_top > self.height():
                break
            line_state = read_line_state(block)
            tag_color = get_type_color(line_state.element_type, is_dark) or self.palette().color(
                QPalette.ColorRole.Text
            )
            if block.blockNumber() != current_block_number and fades_other_tags:
                tag_color.setAlphaF(0.55)
            painter.setPen(tag_color)
            first_line_height = block.layout().lineAt(0).height() if block.layout().lineCount() else block_rect.height()
            tag_rect = QRectF(0, line_top, self.width() - _TAG_RIGHT_PADDING, first_line_height)
            alignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            painter.drawText(tag_rect, alignment, self._page_layout.tags.get(line_state.element_type, ""))
            block = block.next()
        painter.end()
