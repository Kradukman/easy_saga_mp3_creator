"""The tabs of a feature as a row of buttons (Script feature: Script, Scenes, Characters…; Rushes: Rushes, Characters).

Exclusive checkable buttons, with their counts in their text; the row wraps when narrow, so it never sets a
minimum width.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QToolButton, QWidget

from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.theme import spacing


class ViewButtonRow(QWidget):
    """One button per view key, in order; the first is checked."""

    view_selected = Signal(str)  # the clicked view's key

    def __init__(self, view_keys: tuple[str, ...]) -> None:
        super().__init__()
        self._view_button_group = QButtonGroup(self)
        self.view_buttons = {view_key: QToolButton(checkable=True) for view_key in view_keys}
        row_layout = FlowLayout(self, spacing.SPACING_XS, spacing.SPACING_XS)  # wraps when narrow: no minimum width
        row_layout.setContentsMargins(spacing.SPACING_S, spacing.SPACING_S, spacing.SPACING_S, spacing.SPACING_XS)
        for view_key, view_button in self.view_buttons.items():
            self._view_button_group.addButton(view_button)
            view_button.clicked.connect(lambda _checked, key=view_key: self.view_selected.emit(key))
            row_layout.addWidget(view_button)
        if view_keys:
            self.view_buttons[view_keys[0]].setChecked(True)

    def select_view(self, view_key: str) -> None:
        """Check the button of a view (without emitting view_selected)."""
        self.view_buttons[view_key].setChecked(True)
