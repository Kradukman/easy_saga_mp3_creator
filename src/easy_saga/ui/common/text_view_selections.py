"""The extra selections of a script text view, in layers: the character highlight, Reaper's playhead lines, then the
find matches on top; and a block kept in view without moving the user's cursor (`keep_block_in_view`)."""

from PySide6.QtGui import QTextBlock, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

_VIEW_TOP_SHARE = 3  # a block brought into view sits a third of the way down


class SelectionLayers:
    """Keeps both layers of a text view and draws them in order."""

    def __init__(self, text_view: QTextEdit | QPlainTextEdit) -> None:
        self._text_view = text_view
        self._highlight_selections: list[QTextEdit.ExtraSelection] = []
        self._playhead_selections: list[QTextEdit.ExtraSelection] = []
        self._find_selections: list[QTextEdit.ExtraSelection] = []

    def set_highlight_selections(self, highlight_selections: list[QTextEdit.ExtraSelection]) -> None:
        """Replace the highlights' layer and draw the layers again."""
        self._highlight_selections = highlight_selections
        self._draw()

    def set_playhead_selections(self, playhead_selections: list[QTextEdit.ExtraSelection]) -> None:
        """Replace the playhead's layer and draw the layers again."""
        self._playhead_selections = playhead_selections
        self._draw()

    def set_find_selections(self, find_selections: list[QTextEdit.ExtraSelection]) -> None:
        """Replace the find bar's layer and draw the layers again."""
        self._find_selections = find_selections
        self._draw()

    def _draw(self) -> None:
        self._text_view.setExtraSelections(
            self._highlight_selections + self._playhead_selections + self._find_selections
        )


def keep_block_in_view(text_view: QTextEdit | QPlainTextEdit, block: QTextBlock) -> None:
    """Scroll so the block shows (a third of the way down) when it is out of view; the cursor does not move."""
    if not block.isValid():
        return
    block_rect = text_view.cursorRect(QTextCursor(block))
    view_height = text_view.viewport().height()
    if 0 <= block_rect.top() and block_rect.bottom() <= view_height:
        return
    pixels = block_rect.top() - view_height // _VIEW_TOP_SHARE
    scroll_bar = text_view.verticalScrollBar()
    if isinstance(text_view, QPlainTextEdit):  # it scrolls by lines, not pixels
        pixels //= max(1, text_view.fontMetrics().lineSpacing())
    scroll_bar.setValue(scroll_bar.value() + pixels)
