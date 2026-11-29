"""The app's secondary text one way: a muted label that wraps (a hint, an explanation, a status)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from easy_saga.ui.common.theme.style_state import set_text_role


def build_hint_label(is_centered: bool = False) -> QLabel:
    """`is_centered`: an empty list's hint, in the middle of its space."""
    hint_label = QLabel()
    hint_label.setWordWrap(True)
    set_text_role(hint_label, "muted")
    if is_centered:
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return hint_label
