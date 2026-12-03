"""Show a file in the computer's file manager, selected: Finder on macOS, File Explorer on Windows.

On Linux the file managers share no way to select a file: its folder is opened. `get_reveal_action_text` gives the
menu entry's text for the computer the app runs on ("Show in Finder"…).
"""

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QProcess, QUrl
from PySide6.QtGui import QDesktopServices


def get_reveal_action_text() -> str:
    """The menu entry that shows a file, named after this computer's file manager."""
    if sys.platform == "darwin":
        return QCoreApplication.translate("FileReveal", "Show in Finder")
    if sys.platform == "win32":
        return QCoreApplication.translate("FileReveal", "Show in File Explorer")
    return QCoreApplication.translate("FileReveal", "Show in folder")


def reveal_in_file_manager(path: Path) -> bool:
    """Open the file manager on `path`, selected (a folder: opened); False when it could not be started."""
    if path.is_dir():
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    if sys.platform == "darwin":
        return _start("open", ["-R", str(path)])
    if sys.platform == "win32":
        return _start("explorer", [f"/select,{path}"])
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


def _start(program: str, arguments: list[str]) -> bool:
    is_started, _process_id = QProcess.startDetached(program, arguments)
    return is_started
