"""Write script elements to a PDF that looks like the editor: the layout and the user's formatting.

The elements are laid out in a hidden editor (indents, spacing, capitals, colors, fonts…). The
editor's styles are drawn by a syntax highlighter, which a printed document does not keep: each
line is copied into a print document with those styles made real, then printed with QPdfWriter.
"""

from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (
    QFont,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)

from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor

_LETTER_TEXT_WIDTH_INCHES = 6.5  # a layout this wide is meant for US Letter pages, a narrower one for A4
_VERTICAL_MARGIN_MILLIMETERS = 25.4
_MILLIMETERS_PER_INCH = 25.4


def save_pdf_file(
    path: Path,
    script_elements: list[ScriptElement],
    page_layout: ScriptPageLayout,
    display_font: QFont,
    name_formats: dict[str, TextFormat],
    cue_formats: dict[str, TextFormat],
) -> None:
    """Write the elements as a PDF in this layout, with the characters' names and setups' cues formats.

    Raises:
        OSError: The file cannot be written.
    """
    layout_editor = ScriptEditor()
    layout_editor.set_script_font(display_font)
    layout_editor.set_page_layout(page_layout)
    layout_editor.set_name_formats(name_formats, cue_formats)
    layout_editor.set_elements(script_elements)
    print_document = _build_print_document(layout_editor)
    pdf_writer = QPdfWriter(str(path))
    pdf_writer.setResolution(layout_editor.logicalDpiX())  # the editor's indents are screen pixels
    pdf_writer.setPageLayout(_build_page_layout(page_layout.text_width))
    print_document.print_(pdf_writer)
    layout_editor.deleteLater()
    if not path.exists() or path.stat().st_size == 0:
        raise OSError(f"{path} could not be written")


def _build_print_document(layout_editor: ScriptEditor) -> QTextDocument:
    """A copy of the editor's text where every drawn style is a real format of the letters."""
    print_document = QTextDocument()
    print_document.setDefaultFont(layout_editor.document().defaultFont())
    print_cursor = QTextCursor(print_document)
    block = layout_editor.document().firstBlock()
    is_first_block = True
    while block.isValid():
        if is_first_block:
            print_cursor.setBlockFormat(block.blockFormat())
            is_first_block = False
        else:
            print_cursor.insertBlock(block.blockFormat())
        _copy_block_text(print_cursor, block)
        block = block.next()
    return print_document


def _copy_block_text(print_cursor: QTextCursor, block: QTextBlock) -> None:
    """The line's text, each letter with its own format and the style drawn on it."""
    text = block.text()
    drawn_formats = [
        (format_range.start, format_range.length, QTextCharFormat(format_range.format))
        for format_range in block.layout().formats()
    ]
    position = 0
    while position < len(text):
        letter_format = _get_letter_format(block, position, drawn_formats)
        end = position + 1
        while end < len(text) and _get_letter_format(block, end, drawn_formats) == letter_format:
            end += 1
        print_cursor.insertText(text[position:end], letter_format)
        position = end


def _get_letter_format(
    block: QTextBlock, position: int, drawn_formats: list[tuple[int, int, QTextCharFormat]]
) -> QTextCharFormat:
    letter_format = QTextCharFormat()
    fragment_iterator = block.begin()
    while not fragment_iterator.atEnd():
        fragment = fragment_iterator.fragment()
        if fragment.position() <= block.position() + position < fragment.position() + fragment.length():
            letter_format = QTextCharFormat(fragment.charFormat())
            break
        fragment_iterator += 1
    for start, length, drawn_format in drawn_formats:
        if start <= position < start + length:
            letter_format.merge(drawn_format)
    return letter_format


def _build_page_layout(text_width_inches: float) -> QPageLayout:
    """A Letter or A4 page whose side margins leave the layout's text width."""
    page_size = QPageSize(
        QPageSize.PageSizeId.Letter if text_width_inches >= _LETTER_TEXT_WIDTH_INCHES else QPageSize.PageSizeId.A4
    )
    page_width_millimeters = page_size.size(QPageSize.Unit.Millimeter).width()
    side_margin = max((page_width_millimeters - text_width_inches * _MILLIMETERS_PER_INCH) / 2, 10.0)
    margins = QMarginsF(side_margin, _VERTICAL_MARGIN_MILLIMETERS, side_margin, _VERTICAL_MARGIN_MILLIMETERS)
    return QPageLayout(page_size, QPageLayout.Orientation.Portrait, margins, QPageLayout.Unit.Millimeter)
