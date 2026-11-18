"""Scrolling helpers shared by the text views (QTextEdit scrolls in pixels, QPlainTextEdit in lines)."""

from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

_TOP_THIRD_SCROLL_PASSES = 3  # a few passes absorb wrapped lines


def scroll_cursor_to_top_third(text_widget: QTextEdit | QPlainTextEdit) -> None:
    """Scroll so the cursor line sits a third of the way down the view (as far as the scrollbar allows)."""
    scroll_bar = text_widget.verticalScrollBar()
    target_top = text_widget.viewport().height() // 3
    for _pass in range(_TOP_THIRD_SCROLL_PASSES):
        pixel_offset = text_widget.cursorRect().top() - target_top
        if isinstance(text_widget, QPlainTextEdit):
            scroll_step = round(pixel_offset / text_widget.fontMetrics().lineSpacing())
        else:
            scroll_step = pixel_offset
        previous_value = scroll_bar.value()
        scroll_bar.setValue(previous_value + scroll_step)
        if scroll_bar.value() == previous_value:
            return
