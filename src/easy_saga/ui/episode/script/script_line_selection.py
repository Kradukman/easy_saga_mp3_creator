"""The script lines selected in a text of the script (the editor or the original text)."""

from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from easy_saga.core.episode.script.script_line_lookup import ScriptLineLookup
from easy_saga.ui.episode.script.editor.editor_document import get_element_index


def list_selected_lines(
    text: QTextEdit | QPlainTextEdit, line_lookup: ScriptLineLookup, has_element_blocks: bool
) -> list[int]:
    """The analysis lines the selection touches (the cursor's line without a selection; none on an empty line).

    `has_element_blocks`: the editor's blocks are elements (its empty blocks are none), the original text's are lines.
    """
    text_cursor = text.textCursor()
    first_block = text.document().findBlock(text_cursor.selectionStart())
    last_block = text.document().findBlock(text_cursor.selectionEnd())
    if last_block != first_block and text_cursor.selectionEnd() == last_block.position():
        last_block = last_block.previous()  # touched at its very start only: not selected
    while last_block != first_block and not last_block.text().strip():
        last_block = last_block.previous()
    if first_block == last_block and not first_block.text().strip():
        return []
    if not has_element_blocks:
        return list(range(first_block.blockNumber(), last_block.blockNumber() + 1))
    elements = range(get_element_index(first_block), get_element_index(last_block) + 1)
    return sorted({line_lookup.element_to_line(element_index) for element_index in elements})
