"""Narrow column on the left of the script editor showing the type of each line (CHAR, DIAL, SFX…).

With Tab changing types, the user must always see the current one. Only the visible
lines are painted, so long scripts stay fast.
Beside the tag of the cursor's line, when it can be dictated alone (a dialog, an indication), a 🎤 starts dictating it;
on the line being dictated a stop square (in the danger color; the status text also says it) stops. A click on it emits
`dictation_clicked`; the keyboard way is Cmd+D or the right-click menu (the gutter takes no focus).
"""

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QMouseEvent, QPainter, QPaintEvent, QPalette, QTextBlock
from PySide6.QtWidgets import QTextEdit, QWidget

from easy_saga.core.episode.script.line_types import is_dictated_alone_type

from easy_saga.ui.episode.script.editor.editor_block_properties import read_line_state
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.theme.active_theme import current_theme, current_tokens
from easy_saga.ui.common.line_type_presentation import get_type_color
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout

GUTTER_WIDTH = 66  # the tag, and the dictation mark before it
_TAG_RIGHT_PADDING = 8
_TAG_FONT_SCALE = 0.75
_DICTATION_MARK_WIDTH = 18
_DICTATE_MARK = "🎤"
_STOP_SQUARE_SHARE = 0.55  # of the line's height


class ElementTypeGutter(QWidget):
    """Paints the layout's tag of each visible line of `editor`, in the type color, and the dictation mark."""

    dictation_clicked = Signal()  # the 🎤 or ⏹ of the cursor's line

    def __init__(self, editor: QTextEdit) -> None:
        super().__init__(editor)
        self._editor = editor
        self._page_layout = US_PODCAST_LAYOUT
        self._dictated_block_number: int | None = None
        editor.verticalScrollBar().valueChanged.connect(self.update)
        editor.document().contentsChanged.connect(self.update)
        editor.cursorPositionChanged.connect(self.update)

    def set_dictated_block_number(self, block_number: int | None) -> None:
        """The line being dictated alone (its ⏹), None when none is."""
        self._dictated_block_number = block_number
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        mark_block = self._find_mark_block()
        if mark_block is not None and self._build_mark_rect(mark_block).contains(event.position()):
            self.dictation_clicked.emit()
            return
        super().mousePressEvent(event)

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
        self._paint_dictation_mark(painter)
        painter.end()

    def _find_mark_block(self) -> QTextBlock | None:
        """The line showing a dictation mark: the one being dictated, else the cursor's line if it can be."""
        if self._dictated_block_number is not None:
            return self._editor.document().findBlockByNumber(self._dictated_block_number)
        cursor_block = self._editor.textCursor().block()
        if self._editor.isReadOnly() or not is_dictated_alone_type(read_line_state(cursor_block).element_type):
            return None
        return cursor_block

    def _build_mark_rect(self, block: QTextBlock) -> QRectF:
        line_top = block.layout().position().y() - self._editor.verticalScrollBar().value()
        line_height = block.layout().lineAt(0).height() if block.layout().lineCount() else self.fontMetrics().height()
        return QRectF(0, line_top, _DICTATION_MARK_WIDTH, line_height)

    def _paint_dictation_mark(self, painter: QPainter) -> None:
        mark_block = self._find_mark_block()
        if mark_block is None or not mark_block.isValid():
            return
        mark_rect = self._build_mark_rect(mark_block)
        if self._dictated_block_number is not None:
            # Stop: a square drawn, not a character (every system has no ⏹ glyph), in the danger color.
            side = min(mark_rect.width(), mark_rect.height()) * _STOP_SQUARE_SHARE
            stop_square = QRectF(0, 0, side, side)
            stop_square.moveCenter(mark_rect.center())
            painter.fillRect(stop_square, current_tokens().color("danger"))
            return
        painter.setFont(self.font())  # the text's size, not the tags' smaller one: a mark to click
        painter.setPen(self.palette().color(QPalette.ColorRole.Text))
        painter.drawText(mark_rect, Qt.AlignmentFlag.AlignCenter, _DICTATE_MARK)
