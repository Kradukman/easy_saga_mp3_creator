"""Dragging script lines (rows of a list) onto a character: what the drag carries.

The drag data is the analysis line indexes of the rows, under this app's own MIME type, so only the views
that know it accept the drop (the Characters tab's table: "these lines are said by this character").
"""

import json

from PySide6.QtCore import QMimeData

SCRIPT_LINES_MIME_TYPE = "application/x-easy-saga-script-lines"


def build_script_lines_mime_data(line_indexes: list[int]) -> QMimeData:
    """The drag data of these lines (analysis line indexes)."""
    mime_data = QMimeData()
    mime_data.setData(SCRIPT_LINES_MIME_TYPE, json.dumps(line_indexes).encode("utf-8"))
    return mime_data


def read_script_lines(mime_data: QMimeData) -> list[int]:
    """The line indexes a drag carries ([] when it carries no script lines)."""
    if not mime_data.hasFormat(SCRIPT_LINES_MIME_TYPE):
        return []
    return [int(line_index) for line_index in json.loads(bytes(mime_data.data(SCRIPT_LINES_MIME_TYPE)).decode())]
