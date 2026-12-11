"""Dragging sounds out of the library's list: what the drag carries.

The sounds are files, as dragged from the computer's file browser: the Sound design lines take them, and so do the
desktop or another program. A format of this app marks them, so the library does not add its own sounds to itself.
"""

from pathlib import Path

from PySide6.QtCore import QMimeData, QUrl

_LIBRARY_SOUNDS_MIME_TYPE = "application/x-easy-saga-library-sounds"


def build_library_sounds_mime_data(sound_paths: list[Path]) -> QMimeData:
    """What dragged library sounds carry: their files, and a mark that they come from the library."""
    mime_data = QMimeData()
    mime_data.setUrls([QUrl.fromLocalFile(str(sound_path)) for sound_path in sound_paths])
    mime_data.setData(_LIBRARY_SOUNDS_MIME_TYPE, b"")
    return mime_data


def are_library_sounds(mime_data: QMimeData) -> bool:
    """The drag comes from the library's own list."""
    return mime_data.hasFormat(_LIBRARY_SOUNDS_MIME_TYPE)
