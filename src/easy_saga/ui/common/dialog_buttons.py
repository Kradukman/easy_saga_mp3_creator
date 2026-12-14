"""The buttons at the bottom of a dialog, one way: OK and Cancel (OK in the accent color), or Close alone.

A dialog may add its own buttons to the box it gets (Delete, Reset…) with `addButton` and a role.
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox

from easy_saga.ui.common.theme.style_state import set_primary_buttons


def build_ok_cancel_buttons(dialog: QDialog) -> QDialogButtonBox:
    """OK (accepts the dialog, in the accent color) and Cancel (rejects it)."""
    button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    button_box.accepted.connect(dialog.accept)
    button_box.rejected.connect(dialog.reject)
    set_primary_buttons(button_box)
    return button_box


def build_close_buttons(dialog: QDialog) -> QDialogButtonBox:
    """Close alone (closes the dialog), as every dialog that only shows or changes settings live."""
    button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    button_box.rejected.connect(dialog.close)
    return button_box
