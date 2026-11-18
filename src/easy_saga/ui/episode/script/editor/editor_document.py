"""The editor's document seen as script elements: one non-empty block per element, its state in the block.

Helpers that read elements from blocks, write elements into blocks and lay a line out; they work on the
`QTextDocument` only (no editor state), so the clipboard, the formatting and the editor share them.
"""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetricsF, QTextBlock, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument

from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout, get_element_page_format
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.line_types import get_line_type, is_direction_type
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    EditorLineState,
    build_inline_type_format,
    build_source_run_format,
    build_user_format,
    list_format_runs,
    list_inline_ranges,
    list_source_runs,
    read_line_state,
    write_line_state,
)

# Indent of a line indented in the source file, in the original formatting layout (inches).
_SOURCE_INDENT_INCHES = 0.5


def list_element_blocks(document: QTextDocument) -> list[QTextBlock]:
    """The non-empty blocks, in order: block n of this list is element n."""
    element_blocks = []
    block = document.firstBlock()
    while block.isValid():
        if block.text().strip():
            element_blocks.append(block)
        block = block.next()
    return element_blocks


def get_element_index(block: QTextBlock) -> int:
    """Index of a non-empty line among the elements (an empty block gives the next element's index)."""
    element_index = 0
    previous_block = block.previous()
    while previous_block.isValid():
        if previous_block.text().strip():
            element_index += 1
        previous_block = previous_block.previous()
    return element_index


def build_element_from_block(block: QTextBlock) -> ScriptElement:
    """The element a block holds: its type, text, inline directions and formats."""
    line_state = read_line_state(block)
    inline_segments = ()
    if get_line_type(line_state.element_type).holds_inline_directions:
        inline_segments = tuple(
            InlineSegment(start, end, inline_type) for start, end, inline_type in list_inline_ranges(block)
        )
    return ScriptElement(
        line_state.element_type,
        block.text(),
        line_state.is_in_speech and is_direction_type(line_state.element_type),
        inline_segments,
        runs=list_source_runs(block),
        format_runs=list_format_runs(block),
        is_centered=line_state.is_centered,
        is_indented=line_state.is_indented,
    )


def build_line_state(script_element: ScriptElement) -> EditorLineState:
    """Line state of an element written in the editor (a direction has no origin type of its own)."""
    return EditorLineState(
        script_element.element_type,
        None if is_direction_type(script_element.element_type) else script_element.element_type,
        script_element.is_in_speech,
        script_element.is_centered,
        script_element.is_indented,
    )


def write_element_text(insert_cursor: QTextCursor, script_element: ScriptElement) -> None:
    """Insert the element's text at the cursor, its inline directions typed as such."""
    written_until = 0
    for inline_segment in script_element.inline_segments:
        insert_cursor.insertText(script_element.text[written_until : inline_segment.start], QTextCharFormat())
        insert_cursor.insertText(
            script_element.text[inline_segment.start : inline_segment.end],
            build_inline_type_format(inline_segment.element_type),
        )
        written_until = inline_segment.end
    insert_cursor.insertText(script_element.text[written_until:], QTextCharFormat())


def write_element_formats(block: QTextBlock, script_element: ScriptElement) -> None:
    """Store the source formatting and the user's formatting of the element's words on the line just written."""
    run_cursor = QTextCursor(block)
    for text_run in script_element.runs:
        _select_in_block(run_cursor, block, text_run.start, text_run.end)
        run_cursor.mergeCharFormat(build_source_run_format(text_run))
    for format_run in script_element.format_runs:
        _select_in_block(run_cursor, block, format_run.start, format_run.end)
        run_cursor.mergeCharFormat(build_user_format(format_run.text_format))


def write_element(insert_cursor: QTextCursor, script_element: ScriptElement, block_format: QTextBlockFormat) -> None:
    """The element in the cursor's (empty) block: its layout, text and formats."""
    insert_cursor.setBlockFormat(block_format)
    write_element_text(insert_cursor, script_element)
    write_element_formats(insert_cursor.block(), script_element)


def build_block_format(
    page_layout: ScriptPageLayout, line_state: EditorLineState, document: QTextDocument, dots_per_inch: float
) -> QTextBlockFormat:
    """Indents and spacing of the layout for this line, plus its stored type."""
    element_format = get_element_page_format(page_layout, line_state.element_type, line_state.is_in_speech)
    line_height = QFontMetricsF(document.defaultFont()).lineSpacing()
    block_format = QTextBlockFormat()
    left_indent = element_format.left_indent
    if page_layout.uses_source_formatting:
        if line_state.is_centered:
            block_format.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        if line_state.is_indented:
            left_indent += _SOURCE_INDENT_INCHES
    block_format.setLeftMargin(left_indent * dots_per_inch)
    block_format.setRightMargin(element_format.right_indent * dots_per_inch)
    block_format.setTopMargin(element_format.space_above * line_height)
    write_line_state(block_format, line_state)
    return block_format


def without_user_formats(page_layout: ScriptPageLayout) -> ScriptPageLayout:
    """The layout without the user's text, character and setup formats (what changes the lines' layout)."""
    return replace(page_layout, text_formats={}, character_formats={}, setup_formats={})


def _select_in_block(text_cursor: QTextCursor, block: QTextBlock, start: int, end: int) -> None:
    text_cursor.setPosition(block.position() + start)
    text_cursor.setPosition(block.position() + min(end, len(block.text())), QTextCursor.MoveMode.KeepAnchor)
