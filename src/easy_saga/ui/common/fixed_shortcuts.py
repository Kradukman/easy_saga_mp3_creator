"""The shortcuts of the app that are not in Settings ▸ Shortcuts, written once: each open episode's Script tab and
Finish page has its own action for them, so they are not one editable menu action.

Settings ▸ Shortcuts refuses to give one of these keys to a menu action (`find_fixed_shortcut_name`): the two would
clash without a word. Keys of a widget's own use (F2 edits a table's cell, Space, Delete) are left out: the menu
actions may use them (F2 renames a character on Windows and Linux).
"""

import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QKeySequence

LIVE_TYPING_SHORTCUT = "Ctrl+Shift+D"  # Cmd+Shift+D on macOS: Livetyping on / off
LINE_DICTATION_SHORTCUT = "Ctrl+D"  # Cmd+D on macOS: dictate the cursor's line, or stop
# Find ▸ Replace in the script: Ctrl+H elsewhere; on macOS Cmd+H hides the app.
REPLACE_SHORTCUT = "Ctrl+Alt+F" if sys.platform == "darwin" else "Ctrl+H"
NEXT_TO_CHECK_SHORTCUT = "F8"  # Finish ▸ SRT Analysis: the next subtitle to check


def find_fixed_shortcut_name(sequence: QKeySequence) -> str | None:
    """The translated name of the fixed shortcut using these keys, or None."""
    for shortcut, name in _list_fixed_shortcuts():
        if not sequence.isEmpty() and QKeySequence(shortcut) == sequence:
            return name
    return None


def _list_fixed_shortcuts() -> list[tuple[str, str]]:
    return [
        (LIVE_TYPING_SHORTCUT, QCoreApplication.translate("FixedShortcuts", "Livetyping")),
        (LINE_DICTATION_SHORTCUT, QCoreApplication.translate("FixedShortcuts", "Dictate the line")),
        (REPLACE_SHORTCUT, QCoreApplication.translate("FixedShortcuts", "Replace in the script")),
        (NEXT_TO_CHECK_SHORTCUT, QCoreApplication.translate("FixedShortcuts", "Next subtitle to check")),
    ]
