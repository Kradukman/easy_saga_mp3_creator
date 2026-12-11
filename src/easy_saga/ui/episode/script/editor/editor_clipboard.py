"""Copy / cut / paste in the script editor keep the type of each line, also from one episode to another.

The clipboard holds the plain text (for other apps) and the selected lines as typed elements (JSON).

A QMimeData made in Python is a PySide wrapper whose C++ side calls back into the Python object: the clipboard
keeps the C++ side, so the Python object is kept too (`_keep_alive`), and the clipboard lets it go before Python
stops (`_release_at_exit`). Without that, the app crashed on quit after a copy.
"""

import atexit

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QGuiApplication, QTextCursor, QTextDocument

from easy_saga.core.episode.script.editing.script_element_clipboard import (
    ELEMENTS_MIME_TYPE,
    clip_element,
    read_elements_json,
    write_elements_json,
)
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.ui.episode.script.editor.editor_document import build_element_from_block


def build_selection_mime_data(document: QTextDocument, text_cursor: QTextCursor) -> QMimeData:
    """Plain text, plus the selected lines as typed elements for the script editors."""
    # A plain QMimeData: Qt's own one lists fixed formats, so the clipboard would drop the elements.
    mime_data = QMimeData()
    mime_data.setText(text_cursor.selection().toPlainText())
    _keep_alive(mime_data)
    mime_data.setData(
        ELEMENTS_MIME_TYPE, write_elements_json(_list_selected_elements(document, text_cursor)).encode("utf-8")
    )
    return mime_data


def has_elements(mime_data: QMimeData) -> bool:
    """True when the clipboard holds script elements copied in the app."""
    return mime_data.hasFormat(ELEMENTS_MIME_TYPE)


def read_pasted_elements(mime_data: QMimeData) -> list[ScriptElement]:
    """The typed lines of copied script lines ([] for anything else)."""
    if not has_elements(mime_data):
        return []
    return read_elements_json(bytes(mime_data.data(ELEMENTS_MIME_TYPE)).decode("utf-8"))


_kept_mime_data: list[QMimeData] = []


def _keep_alive(mime_data: QMimeData) -> None:
    """Keep the new data (for the clipboard or a drag) and the clipboard's data; let the others go."""
    clipboard_data = QGuiApplication.clipboard().mimeData()
    _kept_mime_data[:] = [kept for kept in _kept_mime_data if kept is clipboard_data] + [mime_data]


@atexit.register
def _release_at_exit() -> None:
    """Before Python stops: the clipboard must not hold data whose Python object is about to go."""
    if QGuiApplication.instance() is not None and QGuiApplication.clipboard().mimeData() in _kept_mime_data:
        QGuiApplication.clipboard().clear()
    _kept_mime_data.clear()


def _list_selected_elements(document: QTextDocument, text_cursor: QTextCursor) -> list[ScriptElement]:
    """Each line touched by the selection, cut to the selected part (first and last lines)."""
    selection_start, selection_end = text_cursor.selectionStart(), text_cursor.selectionEnd()
    selected_elements = []
    block = document.findBlock(selection_start)
    while block.isValid() and block.position() <= selection_end:
        start_in_line = max(selection_start - block.position(), 0)
        end_in_line = min(selection_end - block.position(), len(block.text()))
        selected_elements.append(clip_element(build_element_from_block(block), start_in_line, end_in_line))
        block = block.next()
    return selected_elements
